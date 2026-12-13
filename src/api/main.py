"""
FastAPI Backend Service cho Hệ thống Chatbot Multi-Agent + GraphRAG:
  - Hỗ trợ Đăng nhập bằng Google (Google Identity Services + chế độ Demo Google local khi chưa cấu hình Client ID)
  - Lưu trữ bền vững lịch sử cuộc trò chuyện cũ theo tài khoản người dùng bằng SQLite (src/api/db.py)
  - Hỗ trợ 4 chế độ kiến trúc: multi_agent, graphrag, single_agent, baseline_rag
"""

import base64
import hashlib
import hmac
import json
import re
import sys
import time
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.agents.multi_agent import run_multi_agent
from src.agents.single_agent import run_single_agent
from src.api.db import (
    append_message,
    authenticate_local_user,
    delete_conversation,
    ensure_conversation,
    get_conversation_detail,
    get_recent_history_for_llm,
    get_user_by_id,
    init_db,
    list_conversations,
    register_local_user,
    upsert_google_user,
)
from src.config import AUTH_SECRET_KEY, GOOGLE_CLIENT_ID
from src.graphrag.graph_rag import run_graphrag
from src.graphrag.neo4j_client import get_neo4j_graph
from src.rag.baseline_rag import run_baseline_rag
from src.rag.vector_store import get_vector_store

init_db()

app = FastAPI(
    title="Chatbot Hành chính công Multi-Agent + GraphRAG",
    description="API hỗ trợ tra cứu, kiểm tra thành phần hồ sơ, hướng dẫn thủ tục Hộ tịch & Cư trú và lưu lịch sử trò chuyện theo tài khoản Google.",
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Lưu tạm lịch sử trong RAM cho khách chưa đăng nhập
GUEST_HISTORIES: dict[str, list[dict]] = {}
MAX_HISTORY_TURNS = 12


# ==================== TOKEN PHIÊN (HMAC-SHA256) ====================

def _sign_token(user_id: str, ttl_sec: int = 86400 * 30) -> str:
    payload = json.dumps({"uid": user_id, "exp": int(time.time()) + ttl_sec}).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_token(auth_header: Optional[str]) -> Optional[dict]:
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if data.get("exp", 0) < int(time.time()):
            return None
        return get_user_by_id(data["uid"])
    except Exception:
        return None


def _require_user(auth_header: Optional[str]) -> dict:
    user = _verify_token(auth_header)
    if not user:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập bằng tài khoản Google để xem lịch sử.")
    return user


# ==================== PYDANTIC SCHEMAS ====================

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default")
    conversation_id: Optional[str] = Field(default=None)
    mode: Literal["multi_agent", "graphrag", "baseline_rag", "single_agent"] = Field(default="multi_agent")


class ResetRequest(BaseModel):
    session_id: str = Field(default="default")


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10, description="Google ID Token (JWT) từ Google Identity Services")


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


# ==================== ROUTES ====================

@app.get("/", include_in_schema=False)
def root_info():
    return {
        "service": "Chatbot Hành chính công Multi-Agent + GraphRAG",
        "docs": "/docs",
        "health": "/api/health",
        "web_ui": "http://localhost:8080",
    }


@app.get("/api/health")
def health_check():
    neo4j_info = {"status": "disconnected"}
    try:
        neo4j_info = get_neo4j_graph().health_check()
    except Exception as exc:
        neo4j_info = {"status": "error", "detail": str(exc)}

    vector_info = {"status": "not_loaded"}
    try:
        store = get_vector_store()
        vector_info = {
            "status": "ok",
            "chunks": len(store.chunks),
            "embedding_dim": int(store.embeddings.shape[1]),
        }
    except Exception as exc:
        vector_info = {"status": "error", "detail": str(exc)}

    return {
        "api": "ok",
        "neo4j": neo4j_info,
        "vector_index": vector_info,
        "google_oauth_enabled": bool(GOOGLE_CLIENT_ID),
    }


@app.get("/api/auth/config")
def auth_config():
    return {
        "google_client_id": GOOGLE_CLIENT_ID,
        "google_oauth_enabled": bool(GOOGLE_CLIENT_ID),
    }


@app.post("/api/auth/google")
def auth_google(req: GoogleAuthRequest):
    """Xác thực Google ID Token thật bằng google.oauth2.id_token."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=400,
            detail="Máy chủ chưa cấu hình GOOGLE_CLIENT_ID trong .env. Hãy dùng đăng nhập Gmail nhanh hoặc thêm GOOGLE_CLIENT_ID.",
        )
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        idinfo = id_token.verify_oauth2_token(
            req.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID,
            clock_skew_in_seconds=60,
        )
        sub = str(idinfo["sub"])
        email = str(idinfo.get("email", ""))
        name = str(idinfo.get("name") or email.split("@")[0])
        picture = str(idinfo.get("picture", ""))
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Token Google không hợp lệ: {exc}")

    user = upsert_google_user(google_sub=sub, email=email, name=name, picture=picture)
    return {"token": _sign_token(user["id"]), "user": user}


@app.post("/api/auth/register")
def auth_register(req: RegisterRequest):
    """Đăng ký tài khoản mới bằng Email + Mật khẩu (băm PBKDF2-HMAC-SHA256)."""
    email = req.email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Địa chỉ email không hợp lệ.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu phải có ít nhất 6 ký tự.")
    try:
        user = register_local_user(email=email, password=req.password, name=req.name)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"token": _sign_token(user["id"]), "user": user}


@app.post("/api/auth/login")
def auth_login(req: LoginRequest):
    """Đăng nhập bằng Email & Mật khẩu đã đăng ký (từ chối email chưa tồn tại hoặc sai mật khẩu)."""
    user, err = authenticate_local_user(email=req.email, password=req.password)
    if not user:
        raise HTTPException(status_code=401, detail=err)
    return {"token": _sign_token(user["id"]), "user": user}


@app.get("/api/auth/me")
def auth_me(authorization: Optional[str] = Header(default=None)):
    user = _require_user(authorization)
    return {"user": user}


@app.get("/api/conversations")
def api_list_conversations(authorization: Optional[str] = Header(default=None)):
    user = _require_user(authorization)
    return {"conversations": list_conversations(user["id"])}


@app.get("/api/conversations/{conversation_id}")
def api_get_conversation(conversation_id: str, authorization: Optional[str] = Header(default=None)):
    user = _require_user(authorization)
    detail = get_conversation_detail(user["id"], conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc trò chuyện.")
    return detail


@app.delete("/api/conversations/{conversation_id}")
def api_delete_conversation(conversation_id: str, authorization: Optional[str] = Header(default=None)):
    user = _require_user(authorization)
    ok = delete_conversation(user["id"], conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc trò chuyện để xóa.")
    return {"status": "deleted", "conversation_id": conversation_id}


@app.get("/api/procedures")
def list_procedures(
    linh_vuc: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    try:
        procs = get_neo4j_graph().list_procedures()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối Neo4j: {exc}")

    if linh_vuc:
        lv_low = linh_vuc.strip().lower()
        procs = [p for p in procs if lv_low in (p.get("linh_vuc") or "").lower()]

    if q:
        q_low = q.strip().lower()
        procs = [
            p for p in procs
            if q_low in (p.get("ten_thu_tuc") or "").lower()
            or q_low in (p.get("ma_thu_tuc") or "").lower()
        ]

    return {"total": len(procs), "procedures": procs}


@app.post("/api/chat/reset")
def reset_chat(req: ResetRequest):
    GUEST_HISTORIES.pop(req.session_id, None)
    return {"status": "ok", "session_id": req.session_id}


@app.post("/api/chat")
def chat(req: ChatRequest, authorization: Optional[str] = Header(default=None)):
    question = req.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Câu hỏi không được để trống.")

    user = _verify_token(authorization)
    conv_id: Optional[str] = None

    if user:
        conv_id = ensure_conversation(
            user_id=user["id"],
            conversation_id=req.conversation_id,
            first_question=question,
            mode=req.mode,
        )
        history = get_recent_history_for_llm(user["id"], conv_id, limit=MAX_HISTORY_TURNS)
    else:
        history = GUEST_HISTORIES.setdefault(req.session_id, [])

    try:
        if req.mode == "multi_agent":
            res = run_multi_agent(question, chat_history=history)
        elif req.mode == "single_agent":
            res = run_single_agent(question, chat_history=history)
        elif req.mode == "graphrag":
            res = run_graphrag(question)
            res.setdefault("intent", "graphrag")
            res.setdefault("agent_used", "GraphRAG Pipeline")
            res.setdefault("tools_called", [])
            res["reasoning_steps"] = res.get("reasoning_trace", [])
        else:
            res = run_baseline_rag(question)
            res.setdefault("intent", "baseline_rag")
            res.setdefault("agent_used", "Baseline RAG (Vector-only)")
            res.setdefault("tools_called", [])
            res.setdefault(
                "reasoning_steps",
                [f"Vector Search thuần túy (top_k=5), điểm tương đồng cao nhất = {res.get('max_vector_score', 0)}"],
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý hệ thống AI: {exc}")

    answer_text = res.get("answer", "")
    meta = {
        "mode": res.get("mode", req.mode),
        "intent": res.get("intent", ""),
        "agent_used": res.get("agent_used", ""),
        "model_used": res.get("model_used", ""),
        "out_of_scope": bool(res.get("out_of_scope", False)),
        "sources": res.get("sources", []),
        "legal_bases": res.get("legal_bases", []),
        "tools_called": res.get("tools_called", []),
        "reasoning_steps": res.get("reasoning_steps", []),
        "retrieved_procedure_codes": res.get("retrieved_procedure_codes", []),
        "latency_ms": res.get("latency_ms", 0.0),
    }

    if user and conv_id:
        append_message(conv_id, "user", question)
        append_message(conv_id, "assistant", answer_text, meta=meta)
    else:
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer_text})
        if len(history) > MAX_HISTORY_TURNS:
            GUEST_HISTORIES[req.session_id] = history[-MAX_HISTORY_TURNS:]

    return {
        "session_id": req.session_id,
        "conversation_id": conv_id,
        "answer": answer_text,
        **meta,
    }
