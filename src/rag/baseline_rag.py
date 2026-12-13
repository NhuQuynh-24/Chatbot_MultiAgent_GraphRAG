"""
Module RAG truyền thống (Baseline) — chỉ dùng Vector Search thuần túy + Gemini LLM.
Dùng làm mốc đối chứng so sánh với GraphRAG trong thực nghiệm Tuần 8 (PI 4.1).
"""

import time
from src.llm import generate_text
from src.prompts import SYSTEM_PROMPT_SYNTHESIS, OUT_OF_SCOPE_MESSAGE
from src.rag.vector_store import get_vector_store

# Ngưỡng độ tương đồng tối thiểu cho câu hỏi trong phạm vi Hộ tịch & Cư trú
MIN_VECTOR_SCORE_THRESHOLD = 0.58


def run_baseline_rag(
    question: str,
    top_k: int = 5,
    linh_vuc: str | None = None,
) -> dict:
    """
    Chạy quy trình RAG truyền thống:
      Query -> Vector Search (top_k) -> Lắp Context -> Gemini LLM sinh câu trả lời có dẫn nguồn.
    """
    t0 = time.perf_counter()
    store = get_vector_store()
    chunks = store.search_vector_only(question, top_k=top_k, linh_vuc=linh_vuc)

    max_vec_score = max((c["vector_score"] for c in chunks), default=0.0)
    retrieved_codes = list(dict.fromkeys(c["ma_thu_tuc"] for c in chunks))

    # Kiểm tra ngoài phạm vi dựa trên ngưỡng tương đồng vector
    if max_vec_score < MIN_VECTOR_SCORE_THRESHOLD:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "mode": "baseline_rag",
            "question": question,
            "answer": OUT_OF_SCOPE_MESSAGE,
            "out_of_scope": True,
            "max_vector_score": max_vec_score,
            "retrieved_procedure_codes": retrieved_codes,
            "retrieved_chunks": chunks,
            "sources": [],
            "legal_bases": [],
            "model_used": "none (threshold_blocked)",
            "latency_ms": latency_ms,
        }

    # Lắp ghép ngữ cảnh thuần văn bản từ top-k chunks
    context_blocks = []
    sources_map = {}
    legal_set = []
    for i, c in enumerate(chunks, start=1):
        context_blocks.append(
            f"[Đoạn {i} | Mã: {c['ma_thu_tuc']} | Thủ tục: {c['ten_thu_tuc']} | Điểm: {c['vector_score']}]\n"
            f"{c['text']}\n"
            f"Nguồn URL: {c['nguon_url']}"
        )
        sources_map[c["ma_thu_tuc"]] = {
            "ma_thu_tuc": c["ma_thu_tuc"],
            "ten_thu_tuc": c["ten_thu_tuc"],
            "url": c["nguon_url"],
        }
        for code in [x.strip() for x in c.get("can_cu_phap_ly", "").split(";") if x.strip()]:
            if code not in legal_set:
                legal_set.append(code)

    context_str = "\n\n---\n\n".join(context_blocks)
    user_prompt = (
        f"NGỮ CẢNH TRUY XUẤT (RAG TRUYỀN THỐNG):\n{context_str}\n\n"
        f"CÂU HỎI CỦA NGƯỜI DÙNG:\n{question}\n\n"
        "Hãy trả lời chính xác, rõ ràng, đầy đủ căn cứ pháp lý và dẫn nguồn URL dựa trên ngữ cảnh trên."
    )

    answer, model_used = generate_text(
        prompt=user_prompt,
        system_instruction=SYSTEM_PROMPT_SYNTHESIS,
        temperature=0.1,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "mode": "baseline_rag",
        "question": question,
        "answer": answer,
        "out_of_scope": False,
        "max_vector_score": max_vec_score,
        "retrieved_procedure_codes": retrieved_codes,
        "retrieved_chunks": chunks,
        "sources": list(sources_map.values()),
        "legal_bases": legal_set,
        "model_used": model_used,
        "latency_ms": latency_ms,
    }
