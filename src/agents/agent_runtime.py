"""
Lõi thực thi chung cho Tool-Calling Agent (dùng LangChain + Gemini API).
Đảm bảo:
  - Tự động fallback model khi gặp 503/429 (gemini-3.5-flash-lite -> gemini-4-argon -> gemini-4-hydrogen)
  - Vòng lặp ReAct Tool Calling rõ ràng (tối đa max_iterations vòng)
  - Tự động thu thập nhật ký tools_called, retrieved_procedure_codes, sources, legal_bases và reasoning_steps.
"""

import json
import re
import time
from typing import Any
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from src.config import GOOGLE_API_KEY, GEMINI_MODEL

CANDIDATE_MODELS = [
    GEMINI_MODEL,
    "gemini-3.5-flash-lite",
    "gemini-4-argon",
    "gemini-4-hydrogen",
]


def _get_model_list() -> list[str]:
    seen = set()
    ordered = []
    for m in CANDIDATE_MODELS:
        if m and m not in seen:
            seen.add(m)
            ordered.append(m)
    return ordered


def extract_text_content(content: Any) -> str:
    """Chuẩn hóa nội dung trả về từ LangChain AIMessage (có thể là str hoặc list block)."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return str(content or "").strip()


def invoke_gemini_chat(messages: list, tools: list | None = None) -> tuple[AIMessage, str]:
    """Gọi ChatGoogleGenerativeAI với cơ chế bind_tools và tự động fallback model."""
    last_err: Exception | None = None
    for model_name in _get_model_list():
        for attempt in range(1, 3):
            try:
                kwargs: dict[str, Any] = {
                    "model": model_name,
                    "google_api_key": GOOGLE_API_KEY,
                    "timeout": 30,
                }
                # gemini-3.5-flash-lite dùng sampling mặc định cố định
                if "3.5-flash-lite" not in model_name:
                    kwargs["temperature"] = 0.1

                llm = ChatGoogleGenerativeAI(**kwargs)
                runnable = llm.bind_tools(tools) if tools else llm
                resp = runnable.invoke(messages)
                return resp, model_name
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                if "503" in msg or "service_unavailable" in msg.lower() or "timeout" in msg.lower():
                    break
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    time.sleep(3 * attempt)
                    continue
                raise
    raise RuntimeError(f"Không thể gọi Gemini Chat API sau nhiều lần thử: {last_err}")


def _harvest_metadata_from_tool_json(
    raw_output: str,
    proc_codes: list[str],
    sources_map: dict[str, dict],
    legal_bases: list[str],
) -> None:
    """Trích xuất tự động mã thủ tục, nguồn URL và căn cứ pháp lý từ kết quả JSON của Tool."""
    try:
        data = json.loads(raw_output)
    except Exception:
        return

    def visit(obj: Any) -> None:
        if isinstance(obj, dict):
            ma = obj.get("ma_thu_tuc") or obj.get("ma_thu_tuc_truoc")
            ten = obj.get("ten_thu_tuc") or obj.get("ten_thu_tuc_truoc") or obj.get("ten")
            url = obj.get("url")
            if isinstance(ma, str) and re.match(r"^\d\.\d{6}$", ma):
                if ma not in proc_codes:
                    proc_codes.append(ma)
                if url and ma not in sources_map:
                    sources_map[ma] = {
                        "ma_thu_tuc": ma,
                        "ten_thu_tuc": ten or ma,
                        "url": url,
                    }

            # Thu thập số hiệu văn bản pháp lý
            cc = obj.get("can_cu_phap_ly")
            if isinstance(cc, str):
                for part in cc.split(";"):
                    code = part.strip()
                    if code and code not in legal_bases:
                        legal_bases.append(code)
            elif isinstance(cc, list):
                for item in cc:
                    if isinstance(item, str):
                        code = item.split(" - ")[0].strip()
                        if code and code not in legal_bases:
                            legal_bases.append(code)
            so_hieu = obj.get("so_hieu")
            if isinstance(so_hieu, str) and so_hieu.strip() and so_hieu.strip() not in legal_bases:
                legal_bases.append(so_hieu.strip())

            for v in obj.values():
                visit(v)
        elif isinstance(obj, list):
            for el in obj:
                visit(el)

    visit(data)


def run_tool_calling_agent(
    agent_name: str,
    system_prompt: str,
    question: str,
    tools: list,
    chat_history: list[dict] | None = None,
    max_iterations: int = 4,
) -> dict:
    """
    Chạy vòng lặp ReAct Tool Calling cho một Agent chuyên biệt:
      LLM quyết định gọi Tool -> thực thi Tool -> trả ToolMessage cho LLM -> tổng hợp câu trả lời.
    """
    tool_map = {t.name: t for t in tools}
    messages: list = [SystemMessage(content=system_prompt)]

    for turn in (chat_history or [])[-6:]:
        role = turn.get("role", "")
        content = turn.get("content", "")
        if not content:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))

    messages.append(HumanMessage(content=question))

    tools_called: list[dict] = []
    reasoning_steps: list[str] = []
    proc_codes: list[str] = []
    sources_map: dict[str, dict] = {}
    legal_bases: list[str] = []
    model_used = GEMINI_MODEL

    final_answer = ""
    for step in range(1, max_iterations + 1):
        ai_msg, model_used = invoke_gemini_chat(messages, tools=tools)
        messages.append(ai_msg)

        if not ai_msg.tool_calls:
            final_answer = extract_text_content(ai_msg.content)
            reasoning_steps.append(
                f"{agent_name} tổng hợp câu trả lời cuối cùng bằng {model_used}."
            )
            break

        for tc in ai_msg.tool_calls:
            tname = tc["name"]
            targs = tc.get("args", {})
            tid = tc.get("id", f"call_{step}_{tname}")
            tools_called.append({"tool": tname, "args": targs})
            reasoning_steps.append(
                f"{agent_name} gọi tool `{tname}` với tham số {json.dumps(targs, ensure_ascii=False)}."
            )

            tool_fn = tool_map.get(tname)
            if not tool_fn:
                tool_output = json.dumps({"error": f"Tool '{tname}' không khả dụng cho {agent_name}."})
            else:
                try:
                    tool_output = str(tool_fn.invoke(targs))
                except Exception as exc:
                    tool_output = json.dumps({"error": f"Lỗi thực thi tool {tname}: {exc}"}, ensure_ascii=False)

            _harvest_metadata_from_tool_json(tool_output, proc_codes, sources_map, legal_bases)
            messages.append(ToolMessage(content=tool_output, tool_call_id=tid))
    else:
        # Nếu hết số vòng gọi tool mà model chưa chốt text, yêu cầu tổng hợp câu trả lời cuối
        messages.append(
            HumanMessage(
                content="Hãy tổng hợp câu trả lời hoàn chỉnh bằng tiếng Việt từ toàn bộ dữ liệu các công cụ vừa trả về, kèm Căn cứ pháp lý và Nguồn URL."
            )
        )
        ai_msg, model_used = invoke_gemini_chat(messages, tools=None)
        final_answer = extract_text_content(ai_msg.content)
        reasoning_steps.append(f"{agent_name} chốt câu trả lời sau {max_iterations} vòng gọi tool.")

    return {
        "answer": final_answer,
        "agent_used": agent_name,
        "model_used": model_used,
        "tools_called": tools_called,
        "retrieved_procedure_codes": proc_codes,
        "sources": list(sources_map.values()),
        "legal_bases": legal_bases[:15],
        "reasoning_steps": reasoning_steps,
    }
