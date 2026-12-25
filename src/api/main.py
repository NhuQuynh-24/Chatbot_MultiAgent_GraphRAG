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
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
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
    get_collector_token,
    get_conversation_detail,
    get_recent_history_for_llm,
    get_sync_run_detail,
    get_sync_settings,
    get_user_by_id,
    init_db,
    list_conversations,
    list_sync_history,
    mark_stale_running_syncs_failed,
    register_local_user,
    touch_collector_heartbeat,
    update_sync_settings,
    upsert_google_user,
    verify_collector_token,
)
from src.config import AUTH_SECRET_KEY, GOOGLE_CLIENT_ID, PROCEDURES_JSON_PATH, is_admin_email
from src.graphrag.graph_rag import run_graphrag
from src.graphrag.neo4j_client import get_neo4j_graph
from src.ingestion.sync_dvcqg import (
    apply_collector_submission,
    claim_pending_collector_job,
    fail_collector_job,
    get_live_sync_progress,
    is_sync_running,
    run_sync_pipeline,
    start_sync_in_background,
    test_relay_connection,
    update_collector_job_progress,
    update_procedure_manually,
)
from src.rag.baseline_rag import run_baseline_rag
from src.rag.vector_store import get_vector_store

init_db()
mark_stale_running_syncs_failed()

_SCHEDULER_STOP = threading.Event()


def _sync_scheduler_loop() -> None:
    """Luồng nền kiểm tra lịch tự động cập nhật dữ liệu từ Cổng DVCQG mỗi 20 giây."""
    while not _SCHEDULER_STOP.wait(20):
        try:
            settings = get_sync_settings()
            if not settings.get("enabled"):
                continue
            next_run_str = settings.get("next_run_at") or ""
            if not next_run_str or is_sync_running():
                continue
            next_dt = datetime.fromisoformat(next_run_str)
            if datetime.now(timezone.utc) >= next_dt:
                print(
                    f"[SyncScheduler] Đến lịch tự động đồng bộ Cổng DVCQG ({next_run_str}) -> bắt đầu chạy...",
                    flush=True,
                )
                start_sync_in_background(
                    trigger_type="scheduled",
                    triggered_by="auto-scheduler",
                    dry_run=False,
                    force_rebuild=False,
                )
        except Exception as exc:
            print(f"[SyncScheduler] Lỗi vòng kiểm tra lịch: {exc}", flush=True)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    _SCHEDULER_STOP.clear()
    sched_thread = threading.Thread(
        target=_sync_scheduler_loop,
        name="dvcqg-sync-scheduler",
        daemon=True,
    )
    sched_thread.start()
    yield
    _SCHEDULER_STOP.set()


app = FastAPI(
    title="Chatbot Hành chính công Multi-Agent + GraphRAG",
    description="API hỗ trợ tra cứu, kiểm tra thành phần hồ sơ, hướng dẫn thủ tục Hộ tịch & Cư trú, quản trị tự động cập nhật DVCQG và lưu lịch sử trò chuyện.",
    version="1.3.0",
    lifespan=_lifespan,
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
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập bằng tài khoản Google để tiếp tục.")
    return user


def _require_admin(auth_header: Optional[str]) -> dict:
    user = _require_user(auth_header)
    if not is_admin_email(user.get("email")):
        raise HTTPException(
            status_code=403,
            detail="Tài khoản của bạn không có quyền Quản trị viên (Admin).",
        )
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


class SyncSettingsRequest(BaseModel):
    enabled: bool = Field(default=False)
    interval_minutes: Optional[int] = Field(default=None, ge=5, le=43200)
    interval_hours: Optional[int] = Field(default=None, ge=1, le=720)
    run_hour: int = Field(default=2, ge=0, le=23)
    run_minute: int = Field(default=0, ge=0, le=59)
    auto_rebuild_vector: bool = Field(default=True)
    auto_reload_neo4j: bool = Field(default=True)
    relay_url: Optional[str] = Field(default=None, max_length=300)
    relay_token: Optional[str] = Field(default=None, max_length=200)
    relay_mode: Optional[Literal["relay", "export"]] = Field(default=None)


class TestRelayRequest(BaseModel):
    relay_url: str = Field(default="", max_length=300)
    relay_token: str = Field(default="", max_length=200)


class CollectorProgressRequest(BaseModel):
    run_id: str = Field(..., min_length=4, max_length=64)
    current: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    message: str = Field(default="", max_length=300)
    stage: str = Field(default="fetching", max_length=32)


class CollectorSubmitRequest(BaseModel):
    run_id: Optional[str] = Field(default=None, max_length=64)
    procedures_gz_b64: str = Field(..., min_length=20)
    total_checked: int = Field(default=0, ge=0)
    fetched_ok: int = Field(default=0, ge=0)
    failed_details: list[dict] = Field(default_factory=list)
    duration_ms: float = Field(default=0.0, ge=0.0)
    dry_run: bool = Field(default=False)
    force_rebuild: bool = Field(default=False)
    trigger_type: str = Field(default="manual")
    triggered_by: str = Field(default="vn-collector")


class CollectorFailRequest(BaseModel):
    run_id: str = Field(..., min_length=4, max_length=64)
    error_message: str = Field(default="Lỗi không xác định", max_length=500)


class SyncRunRequest(BaseModel):
    dry_run: bool = Field(default=False)
    force_rebuild: bool = Field(default=False)


class ManualProcedureUpdateRequest(BaseModel):
    ten_thu_tuc: Optional[str] = None
    linh_vuc: Optional[str] = None
    thoi_han_giai_quyet: Optional[str] = None
    le_phi: Optional[str] = None
    hinh_thuc_nop: Optional[list[str]] = None
    co_quan_thuc_hien: Optional[list[dict]] = None
    ket_qua_giai_quyet: Optional[list[dict]] = None
    thanh_phan_ho_so: Optional[list[dict]] = None
    trinh_tu_thuc_hien: Optional[list[dict]] = None
    dieu_kien: Optional[list[dict]] = None
    can_cu_phap_ly: Optional[list[dict]] = None
    note: str = Field(default="", max_length=300)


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


# ==================== ADMIN: TỰ ĐỘNG CẬP NHẬT DỮ LIỆU CỔNG DVCQG ====================

@app.get("/api/admin/sync/status")
def admin_sync_status(authorization: Optional[str] = Header(default=None)):
    admin = _require_admin(authorization)
    health = health_check()
    return {
        "admin": admin,
        "settings": get_sync_settings(),
        "progress": get_live_sync_progress(),
        "kb_health": health,
        "history": list_sync_history(limit=25),
    }


@app.get("/api/admin/sync/settings")
def admin_get_sync_settings(authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    return {"settings": get_sync_settings()}


@app.post("/api/admin/sync/settings")
def admin_save_sync_settings(
    req: SyncSettingsRequest,
    authorization: Optional[str] = Header(default=None),
):
    admin = _require_admin(authorization)
    mins = req.interval_minutes if req.interval_minutes is not None else ((req.interval_hours or 168) * 60)
    saved = update_sync_settings(
        enabled=req.enabled,
        interval_minutes=mins,
        run_hour=req.run_hour,
        run_minute=req.run_minute,
        auto_rebuild_vector=req.auto_rebuild_vector,
        auto_reload_neo4j=req.auto_reload_neo4j,
        updated_by=admin["email"],
        relay_url=req.relay_url,
        relay_token=req.relay_token,
        relay_mode=req.relay_mode,
    )
    return {"status": "saved", "settings": saved}


@app.post("/api/admin/sync/test_relay")
def admin_test_relay(
    req: TestRelayRequest,
    authorization: Optional[str] = Header(default=None),
):
    _require_admin(authorization)
    saved = get_sync_settings(include_secret=True)
    url = (req.relay_url or saved.get("relay_url") or "").strip()
    token = (req.relay_token or saved.get("relay_token") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="Vui lòng nhập URL Service Tenten (VD: https://quinmon.id.vn/dvcqg_sync/api.php).")
    try:
        res = test_relay_connection(url, token)
        return {"ok": True, **res}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Không kết nối được Trạm Tenten: {exc}")


# ==================== VN COLLECTOR AGENT ENDPOINTS ====================

def _require_collector(x_collector_token: Optional[str]) -> None:
    if not verify_collector_token(x_collector_token):
        raise HTTPException(status_code=401, detail="Sai hoặc thiếu X-Collector-Token.")


@app.get("/api/admin/collector/token")
def admin_get_collector_token(authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    return {"collector_token": get_collector_token()}


@app.get("/api/collector/poll")
def collector_poll(
    host: str = Query(default=""),
    x_collector_token: Optional[str] = Header(default=None),
):
    _require_collector(x_collector_token)
    touch_collector_heartbeat(host=host)
    job = claim_pending_collector_job(host=host)
    return {"ok": True, "job": job}


@app.post("/api/collector/progress")
def collector_progress(
    req: CollectorProgressRequest,
    x_collector_token: Optional[str] = Header(default=None),
):
    _require_collector(x_collector_token)
    touch_collector_heartbeat()
    update_collector_job_progress(
        run_id=req.run_id,
        current=req.current,
        total=req.total,
        message=req.message,
        stage=req.stage,
    )
    return {"ok": True}


@app.post("/api/collector/submit")
def collector_submit(
    req: CollectorSubmitRequest,
    x_collector_token: Optional[str] = Header(default=None),
):
    _require_collector(x_collector_token)
    touch_collector_heartbeat()
    try:
        rec = apply_collector_submission(
            run_id=req.run_id,
            procedures_gz_b64=req.procedures_gz_b64,
            total_checked=req.total_checked,
            fetched_ok=req.fetched_ok,
            failed_details=req.failed_details,
            duration_ms=req.duration_ms,
            dry_run=req.dry_run,
            force_rebuild=req.force_rebuild,
            trigger_type=req.trigger_type,
            triggered_by=req.triggered_by,
        )
        return {"ok": True, "record": rec}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi nạp dữ liệu từ Collector: {exc}")


@app.post("/api/collector/fail")
def collector_fail(
    req: CollectorFailRequest,
    x_collector_token: Optional[str] = Header(default=None),
):
    _require_collector(x_collector_token)
    rec = fail_collector_job(run_id=req.run_id, error_message=req.error_message)
    return {"ok": True, "record": rec}


@app.post("/api/admin/sync/run")
def admin_trigger_sync(
    req: SyncRunRequest,
    authorization: Optional[str] = Header(default=None),
):
    admin = _require_admin(authorization)
    if is_sync_running():
        raise HTTPException(
            status_code=409,
            detail="Hệ thống đang chạy một phiên đồng bộ khác. Vui lòng chờ hoàn tất.",
        )
    progress = start_sync_in_background(
        trigger_type="manual",
        triggered_by=admin["email"],
        dry_run=req.dry_run,
        force_rebuild=req.force_rebuild,
    )
    return {"status": "started", "progress": progress}


@app.get("/api/admin/sync/history")
def admin_list_sync_history(
    limit: int = Query(default=30, ge=1, le=100),
    authorization: Optional[str] = Header(default=None),
):
    _require_admin(authorization)
    return {"history": list_sync_history(limit=limit)}


@app.get("/api/admin/sync/history/{run_id}")
def admin_get_sync_history_detail(
    run_id: str,
    authorization: Optional[str] = Header(default=None),
):
    _require_admin(authorization)
    detail = get_sync_run_detail(run_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi lịch sử đồng bộ.")
    return detail


@app.get("/api/admin/procedures")
def admin_list_procedures(authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    if not PROCEDURES_JSON_PATH.exists():
        raise HTTPException(status_code=500, detail="Không tìm thấy tệp dữ liệu thủ tục.")
    procs = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))
    items = [
        {
            "ma_thu_tuc": p["ma_thu_tuc"],
            "ten_thu_tuc": p.get("ten_thu_tuc", ""),
            "linh_vuc": p.get("linh_vuc", ""),
            "co_quan_thuc_hien": [c.get("ten", "") for c in p.get("co_quan_thuc_hien", [])],
            "so_giay_to": len(p.get("thanh_phan_ho_so", [])),
            "so_buoc": len(p.get("trinh_tu_thuc_hien", [])),
            "so_van_ban": len(p.get("can_cu_phap_ly", [])),
        }
        for p in procs
    ]
    return {"total": len(items), "procedures": items}


@app.get("/api/admin/procedures/{ma_thu_tuc}")
def admin_get_procedure(ma_thu_tuc: str, authorization: Optional[str] = Header(default=None)):
    _require_admin(authorization)
    if not PROCEDURES_JSON_PATH.exists():
        raise HTTPException(status_code=500, detail="Không tìm thấy tệp dữ liệu thủ tục.")
    procs = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))
    found = next((p for p in procs if p.get("ma_thu_tuc") == ma_thu_tuc), None)
    if not found:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy thủ tục mã {ma_thu_tuc}.")
    return {"procedure": found}


@app.post("/api/admin/procedures/{ma_thu_tuc}")
def admin_update_procedure(
    ma_thu_tuc: str,
    req: ManualProcedureUpdateRequest,
    authorization: Optional[str] = Header(default=None),
):
    admin = _require_admin(authorization)
    try:
        payload = req.model_dump(exclude_none=True)
        note = payload.pop("note", "")
        result = update_procedure_manually(
            ma_thu_tuc=ma_thu_tuc,
            updates=payload,
            edited_by=admin["email"],
            note=note,
        )
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi lưu & đồng bộ thủ tục: {exc}")
