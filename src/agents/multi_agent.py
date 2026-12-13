"""
Hệ thống Multi-Agent bằng LangGraph (Tuần 6 / PI 1.2, PI 1.3, PI 2.1, PI 3.1, PI 3.3, PI 3.4).

Kiến trúc đồ thị trạng thái (LangGraph StateGraph):
  START
    -> router_node (Bộ điều phối trung tâm: phân loại ý định & kiểm tra phạm vi Hộ tịch/Cư trú)
       ├── 'chao_hoi'       -> greeting_node        -> END
       ├── 'ngoai_pham_vi'  -> out_of_scope_node    -> END
       ├── 'tra_cuu'        -> lookup_agent_node    (Agent Tra cứu + Tools 1, 2, 4) -> END
       ├── 'kiem_tra_ho_so' -> doc_check_agent_node (Agent Kiểm tra hồ sơ + Tools 1, 2, 3, 4) -> END
       └── 'huong_dan'      -> guide_agent_node     (Agent Hướng dẫn thực hiện + Tools 1, 2, 4) -> END
"""

import json
import re
import time
from functools import lru_cache
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from src.prompts import (
    OUT_OF_SCOPE_MESSAGE,
    SYSTEM_PROMPT_DOC_CHECK,
    SYSTEM_PROMPT_GUIDE_AGENT,
    SYSTEM_PROMPT_LOOKUP_AGENT,
    SYSTEM_PROMPT_ROUTER,
)
from src.tools.tthc_tools import DOC_CHECK_TOOLS, GUIDE_TOOLS, LOOKUP_TOOLS
from src.agents.agent_runtime import (
    extract_text_content,
    invoke_gemini_chat,
    run_tool_calling_agent,
)


GREETING_MESSAGE = (
    "Xin chào! Tôi là **Trợ lý AI Thủ tục Hành chính công** sử dụng kiến trúc **Multi-Agent + GraphRAG**.\n\n"
    "Hiện tại tôi hỗ trợ **2 lĩnh vực chuyên sâu: Hộ tịch & Cư trú** (gồm 49 thủ tục chính thức cập nhật 2026 từ Cổng Dịch vụ công Quốc gia) với 3 chức năng chính:\n"
    "1. **Tra cứu thủ tục & pháp lý:** Điều kiện thực hiện, căn cứ pháp lý, thủ tục liên thông/liên quan.\n"
    "2. **Kiểm tra thành phần hồ sơ:** Đối chiếu giấy tờ bạn đang có và chỉ ra giấy tờ còn thiếu.\n"
    "3. **Hướng dẫn thực hiện:** Quy trình từng bước, cơ quan tiếp nhận, hình thức nộp trực tiếp/trực tuyến VNeID, thời hạn và lệ phí.\n\n"
    "Bạn đang cần hỗ trợ thủ tục nào trong lĩnh vực Hộ tịch hoặc Cư trú?"
)

GROUNDING_RULES = """
QUY TẮC TRẢ LỜI SÚC TÍCH & CÓ CĂN CỨ:
1. Bắt buộc gọi Tool tra cứu dữ liệu thật trước khi trả lời; tuyệt đối không tự bịa số liệu, giấy tờ hay văn bản luật.
2. **Ngắn gọn, dễ đọc, đi thẳng vào câu hỏi:** KHÔNG mở bài dài dòng *"Chào bạn, tôi là Trợ lý AI..."*. Dùng gạch đầu dòng ngắn gọn, in đậm ý chính (cơ quan, thời hạn, lệ phí, giấy tờ còn thiếu). Tránh lặp lại thông tin dài dòng không được hỏi.
3. Với câu hỏi liên quan nhiều bước (kết hôn $\\rightarrow$ GXN tình trạng hôn nhân; thuê trọ $\\rightarrow$ xác nhận diện tích; liên thông khai sinh – thường trú), hãy gọi `query_knowledge_graph` để khai thác quan hệ 2-hop từ Neo4j.
4. Nếu thiếu thông tin để kết luận (VD: chưa rõ nhà chính chủ hay thuê trọ), nêu nhanh phần chung và hỏi lại ngắn gọn 2–3 trường hợp để người dùng chọn.
5. Cuối bài chỉ ghi gọn 1 dòng **Căn cứ pháp lý:** (2–4 văn bản tiêu biểu, ví dụ: `68/2020/QH14`, `116/2026/TT-BCA`). KHÔNG cần dán link URL dài vào thân bài vì giao diện đã hiển thị riêng thẻ Nguồn trích dẫn ở phía dưới.
"""


class MultiAgentState(TypedDict, total=False):
    question: str
    chat_history: list[dict]
    intent: str
    router_reason: str
    agent_used: str
    model_used: str
    tools_called: list[dict]
    retrieved_procedure_codes: list[str]
    sources: list[dict]
    legal_bases: list[str]
    reasoning_steps: list[str]
    answer: str
    out_of_scope: bool


VALID_INTENTS = {"tra_cuu", "kiem_tra_ho_so", "huong_dan", "chao_hoi", "ngoai_pham_vi"}


def router_node(state: MultiAgentState) -> dict:
    """Node 1: Bộ điều phối trung tâm phân loại ý định & kiểm tra phạm vi."""
    question = state["question"]
    history = state.get("chat_history") or []

    history_snippet = ""
    if history:
        recent = history[-4:]
        history_snippet = "\nLịch sử hội thoại gần nhất:\n" + "\n".join(
            f"- {t.get('role')}: {t.get('content', '')[:250]}" for t in recent
        )

    router_instruction = (
        f"{SYSTEM_PROMPT_ROUTER}\n\n"
        "Hãy phân tích câu hỏi (kết hợp ngữ cảnh hội thoại nếu có) và CHỈ trả về JSON đúng định dạng:\n"
        '{"intent": "<một trong: tra_cuu | kiem_tra_ho_so | huong_dan | chao_hoi | ngoai_pham_vi>", "reason": "<lý do ngắn gọn 1 câu>"}\n'
        "Lưu ý phân biệt chính xác:\n"
        "- `kiem_tra_ho_so`: Người dùng kể các giấy tờ mình ĐANG CÓ hoặc hỏi 'đủ hồ sơ chưa / còn thiếu giấy gì / cần bổ sung giấy tờ gì'.\n"
        "- `huong_dan`: Người dùng yêu cầu hướng dẫn **trình tự / quy trình / các bước thực hiện / cách làm / cách nộp trực tuyến VNeID** (kể cả khi hỏi kèm nơi nộp, thời hạn, lệ phí).\n"
        "- `tra_cuu`: Người dùng chỉ tra cứu thông tin ngắn gọn (nộp ở cơ quan nào, mất mấy ngày, lệ phí bao nhiêu, điều kiện, căn cứ pháp lý, thủ tục liên quan/liên thông, câu hỏi nhiều bước) mà KHÔNG hỏi trình tự từng bước.\n"
        "- `ngoai_pham_vi`: Hỏi ngoài lĩnh vực Hộ tịch & Cư trú (sổ đỏ/đất đai, thuế, hộ chiếu, bằng lái xe, đăng ký kinh doanh, thời tiết, lập trình...)."
    )

    messages = [
        SystemMessage(content=router_instruction),
        HumanMessage(content=f"{history_snippet}\nCâu hỏi hiện tại: {question}".strip()),
    ]
    ai_msg, model_used = invoke_gemini_chat(messages, tools=None)
    raw = extract_text_content(ai_msg.content)

    intent = "tra_cuu"
    reason = "Mặc định chuyển Agent Tra cứu."
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            cand = str(parsed.get("intent", "")).strip().lower()
            if cand in VALID_INTENTS:
                intent = cand
            if parsed.get("reason"):
                reason = str(parsed["reason"]).strip()
        except Exception:
            pass
    else:
        for cand in VALID_INTENTS:
            if cand in raw.lower():
                intent = cand
                break

    return {
        "intent": intent,
        "router_reason": reason,
        "model_used": model_used,
        "reasoning_steps": [
            f"Bộ điều phối (Router/{model_used}) phân loại ý định: `{intent}` — {reason}"
        ],
    }


def route_decision(
    state: MultiAgentState,
) -> Literal["greeting", "out_of_scope", "lookup_agent", "doc_check_agent", "guide_agent"]:
    intent = state.get("intent", "tra_cuu")
    if intent == "chao_hoi":
        return "greeting"
    if intent == "ngoai_pham_vi":
        return "out_of_scope"
    if intent == "kiem_tra_ho_so":
        return "doc_check_agent"
    if intent == "huong_dan":
        return "guide_agent"
    return "lookup_agent"


def greeting_node(state: MultiAgentState) -> dict:
    q_low = (state.get("question") or "").lower()
    steps = list(state.get("reasoning_steps") or [])
    if any(k in q_low for k in ("cảm ơn", "cam on", "thanks", "ok", "hiểu rồi", "hieu roi", "tạm biệt")):
        reply = "Không có gì ạ! Nếu bạn cần tra cứu thêm thủ tục Hộ tịch hay Cư trú nào khác, cứ nhắn cho tôi nhé."
    else:
        reply = (
            "Xin chào! Tôi hỗ trợ tra cứu, kiểm tra hồ sơ và hướng dẫn **49 thủ tục thuộc lĩnh vực Hộ tịch & Cư trú**.\n"
            "Bạn đang cần hỏi về thủ tục nào?"
        )
    steps.append("Phản hồi xã giao ngắn gọn trực tiếp tại Router (0 tool).")
    return {
        "agent_used": "Router (Greeting)",
        "tools_called": [],
        "retrieved_procedure_codes": [],
        "sources": [],
        "legal_bases": [],
        "out_of_scope": False,
        "reasoning_steps": steps,
        "answer": reply,
    }


def out_of_scope_node(state: MultiAgentState) -> dict:
    steps = list(state.get("reasoning_steps") or [])
    steps.append("Chặn câu hỏi ngoài phạm vi ngay tại Bộ điều phối (không gọi Neo4j/Tools).")
    return {
        "agent_used": "Router (Out-of-Scope Guard)",
        "tools_called": [],
        "retrieved_procedure_codes": [],
        "sources": [],
        "legal_bases": [],
        "out_of_scope": True,
        "reasoning_steps": steps,
        "answer": OUT_OF_SCOPE_MESSAGE,
    }


def lookup_agent_node(state: MultiAgentState) -> dict:
    """Node 2: Agent Tra cứu (tìm thủ tục, điều kiện, suy luận nhiều bước, căn cứ pháp lý)."""
    prompt = (
        f"{SYSTEM_PROMPT_LOOKUP_AGENT}\n\n"
        "CHIẾN LƯỢC GỌI TOOL:\n"
        "- Bước 1: Gọi `semantic_search_procedures` để tìm đúng mã thủ tục (ma_thu_tuc).\n"
        "- Bước 2: Gọi `query_knowledge_graph(ma_thu_tuc, query_type='full')` (hoặc `'related'`/`'conditions'`) để lấy trọn vẹn điều kiện, căn cứ pháp lý và các quan hệ 2-hop trên Neo4j.\n"
        "- Nếu người dùng hỏi theo số hiệu văn bản luật (VD: Thông tư 116/2026/TT-BCA), gọi `lookup_legal_basis`.\n"
        f"{GROUNDING_RULES}"
    )
    res = run_tool_calling_agent(
        agent_name="Agent Tra cứu",
        system_prompt=prompt,
        question=state["question"],
        tools=LOOKUP_TOOLS,
        chat_history=state.get("chat_history"),
    )
    return {
        **res,
        "out_of_scope": False,
        "reasoning_steps": list(state.get("reasoning_steps") or []) + res["reasoning_steps"],
    }


def doc_check_agent_node(state: MultiAgentState) -> dict:
    """Node 3: Agent Kiểm tra thành phần hồ sơ (đối chiếu giấy tờ + hỏi lại nếu thiếu trường hợp)."""
    prompt = (
        f"{SYSTEM_PROMPT_DOC_CHECK}\n\n"
        "CHIẾN LƯỢC GỌI TOOL:\n"
        "- Bước 1: Gọi `semantic_search_procedures` để xác định đúng `ma_thu_tuc`.\n"
        "- Bước 2: Bắt buộc gọi `check_document_completeness(ma_thu_tuc, user_documents=[...], truong_hop=...)` với danh sách giấy tờ người dùng nêu.\n"
        "- Bước 3: Nếu kết quả có `thu_tuc_can_lam_truoc_neu_chua_co_giay_to` hoặc giấy tờ liên quan thủ tục khác, có thể gọi thêm `query_knowledge_graph` để hướng dẫn làm thủ tục trước đó.\n"
        "- LƯU Ý HỎI LẠI: Nếu trường `can_hoi_lai_de_lam_ro_truong_hop` KHÔNG rỗng (người dùng chưa nói rõ thuộc trường hợp nào, VD: nhà chính chủ vs thuê/mượn/ở nhờ, hay tách hộ), hãy trình bày ngắn gọn danh sách giấy tờ cơ bản đã đối chiếu và **chủ động hỏi lại người dùng** thuộc trường hợp nào trong các trường hợp đó để kiểm tra chính xác nhất!\n"
        f"{GROUNDING_RULES}"
    )
    res = run_tool_calling_agent(
        agent_name="Agent Kiểm tra hồ sơ",
        system_prompt=prompt,
        question=state["question"],
        tools=DOC_CHECK_TOOLS,
        chat_history=state.get("chat_history"),
    )
    return {
        **res,
        "out_of_scope": False,
        "reasoning_steps": list(state.get("reasoning_steps") or []) + res["reasoning_steps"],
    }


def guide_agent_node(state: MultiAgentState) -> dict:
    """Node 4: Agent Hướng dẫn thực hiện (trình tự từng bước, nơi nộp, thời hạn, lệ phí)."""
    prompt = (
        f"{SYSTEM_PROMPT_GUIDE_AGENT}\n\n"
        "CHIẾN LƯỢC GỌI TOOL:\n"
        "- Bước 1: Gọi `semantic_search_procedures` để xác định đúng `ma_thu_tuc`.\n"
        "- Bước 2: Gọi `query_knowledge_graph(ma_thu_tuc, query_type='steps')` để lấy đầy đủ trình tự từng bước, cơ quan tiếp nhận, hình thức nộp (trực tiếp / trực tuyến Cổng DVCQG & VNeID), thời hạn giải quyết và lệ phí.\n"
        f"{GROUNDING_RULES}"
    )
    res = run_tool_calling_agent(
        agent_name="Agent Hướng dẫn thực hiện",
        system_prompt=prompt,
        question=state["question"],
        tools=GUIDE_TOOLS,
        chat_history=state.get("chat_history"),
    )
    return {
        **res,
        "out_of_scope": False,
        "reasoning_steps": list(state.get("reasoning_steps") or []) + res["reasoning_steps"],
    }


@lru_cache(maxsize=1)
def build_multi_agent_graph():
    """Biên dịch LangGraph StateGraph cho kiến trúc Multi-Agent."""
    workflow = StateGraph(MultiAgentState)

    workflow.add_node("router", router_node)
    workflow.add_node("greeting", greeting_node)
    workflow.add_node("out_of_scope", out_of_scope_node)
    workflow.add_node("lookup_agent", lookup_agent_node)
    workflow.add_node("doc_check_agent", doc_check_agent_node)
    workflow.add_node("guide_agent", guide_agent_node)

    workflow.add_edge(START, "router")
    workflow.add_conditional_edges(
        "router",
        route_decision,
        {
            "greeting": "greeting",
            "out_of_scope": "out_of_scope",
            "lookup_agent": "lookup_agent",
            "doc_check_agent": "doc_check_agent",
            "guide_agent": "guide_agent",
        },
    )
    workflow.add_edge("greeting", END)
    workflow.add_edge("out_of_scope", END)
    workflow.add_edge("lookup_agent", END)
    workflow.add_edge("doc_check_agent", END)
    workflow.add_edge("guide_agent", END)

    return workflow.compile()


def run_multi_agent(
    question: str,
    chat_history: list[dict] | None = None,
) -> dict[str, Any]:
    """Hàm gọi chính cho hệ thống Multi-Agent + GraphRAG."""
    t0 = time.perf_counter()
    app = build_multi_agent_graph()
    result = app.invoke({
        "question": question,
        "chat_history": chat_history or [],
    })
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "mode": "multi_agent",
        "question": question,
        "intent": result.get("intent", ""),
        "router_reason": result.get("router_reason", ""),
        "agent_used": result.get("agent_used", ""),
        "model_used": result.get("model_used", ""),
        "out_of_scope": bool(result.get("out_of_scope", False)),
        "tools_called": result.get("tools_called", []),
        "retrieved_procedure_codes": result.get("retrieved_procedure_codes", []),
        "sources": result.get("sources", []),
        "legal_bases": result.get("legal_bases", []),
        "reasoning_steps": result.get("reasoning_steps", []),
        "answer": result.get("answer", ""),
        "latency_ms": latency_ms,
    }
