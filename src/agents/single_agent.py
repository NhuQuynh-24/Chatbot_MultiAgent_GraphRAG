"""
Baseline Single-Agent (dùng 1 Agent tổng quát duy nhất giữ cả 4 Tools, không có Bộ điều phối
và không phân tách chuyên gia) — dùng làm đối chứng so sánh với Multi-Agent ở Tuần 8 (PI 4.1).
"""

import time
from typing import Any

from src.tools.tthc_tools import ALL_TOOLS
from src.agents.agent_runtime import run_tool_calling_agent


SINGLE_AGENT_PROMPT = """Bạn là một trợ lý AI duy nhất hỗ trợ người dân về thủ tục hành chính công Việt Nam trong 2 lĩnh vực **Hộ tịch** và **Cư trú**.
Bạn có quyền dùng các công cụ tìm kiếm ngữ nghĩa, truy vấn đồ thị Neo4j, kiểm tra hồ sơ và tra cứu căn cứ pháp lý.

Quy tắc:
- Nếu câu hỏi nằm ngoài lĩnh vực Hộ tịch và Cư trú, hãy từ chối lịch sự và không tự bịa thông tin.
- Khi câu hỏi thuộc Hộ tịch hoặc Cư trú, hãy gọi công cụ phù hợp để lấy dữ liệu chính xác trước khi trả lời.
- Luôn trình bày rõ ràng, kèm **Căn cứ pháp lý** và **Nguồn tham khảo (URL)** từ kết quả công cụ.
"""


def run_single_agent(
    question: str,
    chat_history: list[dict] | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    res = run_tool_calling_agent(
        agent_name="Single-Agent (Baseline)",
        system_prompt=SINGLE_AGENT_PROMPT,
        question=question,
        tools=ALL_TOOLS,
        chat_history=chat_history,
        max_iterations=4,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "mode": "single_agent",
        "question": question,
        "intent": "single_agent",
        "agent_used": res["agent_used"],
        "model_used": res["model_used"],
        "out_of_scope": False,
        "tools_called": res["tools_called"],
        "retrieved_procedure_codes": res["retrieved_procedure_codes"],
        "sources": res["sources"],
        "legal_bases": res["legal_bases"],
        "reasoning_steps": res["reasoning_steps"],
        "answer": res["answer"],
        "latency_ms": latency_ms,
    }
