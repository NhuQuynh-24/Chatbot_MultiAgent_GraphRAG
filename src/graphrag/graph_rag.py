"""
Module GraphRAG hoàn chỉnh (Tuần 5 / PI 3.2 & PI 3.4):
Kết hợp:
  1. Tìm kiếm ngữ nghĩa kết hợp xếp hạng lại (Dense Vector + Sparse BM25 RRF + Boost)
  2. Khai thác Đồ thị tri thức Neo4j (1-hop toàn bộ cấu trúc thủ tục + 2-hop suy luận nhiều bước
     qua quan hệ LIEN_QUAN_DEN, LIEN_THONG_VOI, LA_KET_QUA_CUA, CO_DIEU_KIEN -> YEU_CAU_BO_SUNG)
  3. Tổng hợp câu trả lời có căn cứ pháp lý và dẫn nguồn rõ ràng bằng Gemini LLM.
"""

import time
from src.llm import generate_text
from src.prompts import SYSTEM_PROMPT_SYNTHESIS, OUT_OF_SCOPE_MESSAGE
from src.rag.vector_store import get_vector_store
from src.graphrag.neo4j_client import get_neo4j_graph

MIN_VECTOR_SCORE_THRESHOLD = 0.58


def _format_subgraph_for_llm(
    subgraph: dict,
    multi_hop: dict,
    query: str,
    max_docs: int = 35,
) -> str:
    """Chuyển dữ liệu đồ thị 1-hop + 2-hop thành ngữ cảnh có cấu trúc rõ ràng cho LLM."""
    q_low = query.lower()
    lines = [
        f"=== THỦ TỤC: {subgraph['ten_thu_tuc']} (Mã: {subgraph['ma_thu_tuc']}) ===",
        f"- Lĩnh vực: {subgraph['linh_vuc']}",
        f"- Cơ quan thực hiện: {', '.join(subgraph.get('co_quan_thuc_hien', []))}",
        f"- Hình thức nộp: {subgraph.get('hinh_thuc_nop', '')}",
        f"- Đối tượng thực hiện: {subgraph.get('doi_tuong', '')}",
        f"- Thời hạn giải quyết: {subgraph.get('thoi_han', '')}",
        f"- Lệ phí: {subgraph.get('le_phi', '')}",
        f"- Kết quả giải quyết: {subgraph.get('ket_qua', '')}",
        f"- Nguồn Cổng DVCQG: {subgraph.get('url', '')}",
    ]

    # Điều kiện thực hiện
    conds = [c for c in subgraph.get("dieu_kien", []) if c.get("loai") == "dieu_kien_chung"]
    if conds:
        lines.append("\n[ĐIỀU KIỆN THỰC HIỆN]:")
        for c in conds:
            lines.append(f"  * {c['nhom_truong_hop']}: {c['mo_ta'][:700]}")

    # Thành phần hồ sơ (ưu tiên các trường hợp khớp từ khóa câu hỏi nếu thủ tục có nhiều trường hợp)
    docs = subgraph.get("thanh_phan_ho_so", [])
    if docs:
        grouped: dict[str, list[dict]] = {}
        for d in docs:
            grouped.setdefault(d.get("truong_hop_ap_dung") or "Hồ sơ chung", []).append(d)

        # Xếp hạng nhóm trường hợp theo mức trùng lặp từ khóa với câu hỏi
        q_words = set(w for w in q_low.split() if len(w) >= 2)

        def case_relevance(item: tuple[str, list[dict]]) -> int:
            cname = item[0].lower()
            score = sum(1 for w in q_words if w in cname)
            if cname in ("hồ sơ chung", "* giấy tờ phải nộp:", "* giấy tờ phải xuất trình:"):
                score += 2
            return score

        sorted_groups = sorted(grouped.items(), key=case_relevance, reverse=True)
        lines.append("\n[THÀNH PHẦN HỒ SƠ (TỪ ĐỒ THỊ NEO4J)]:")
        doc_count = 0
        for cname, gdocs in sorted_groups:
            if doc_count >= max_docs:
                lines.append(f"  ... (còn {len(docs) - doc_count} mục hồ sơ ở các trường hợp khác)")
                break
            lines.append(f"  Trường hợp: {cname}")
            for gd in gdocs:
                if doc_count >= max_docs:
                    break
                loai = "Xuất trình" if gd.get("loai") == "xuat_trinh" else "Nộp"
                req = "Bắt buộc" if gd.get("bat_buoc") else "Theo trường hợp"
                extra = ""
                if gd.get("la_ket_qua_cua_ma"):
                    extra = (
                        f" --> [SUY LUẬN ĐỒ THỊ: Giấy tờ này là kết quả của thủ tục "
                        f"{gd['la_ket_qua_cua_ma']} - {gd['la_ket_qua_cua_ten']}]"
                    )
                lines.append(
                    f"    - [{loai} | {req} | Bản chính: {gd.get('ban_chinh', 0)}, Bản sao: {gd.get('ban_sao', 0)}] "
                    f"{gd['ten']}{extra}"
                )
                doc_count += 1

    # Trình tự thực hiện
    steps = subgraph.get("trinh_tu_thuc_hien", [])
    if steps:
        lines.append("\n[TRÌNH TỰ THỰC HIỆN]:")
        for st in steps[:10]:
            lines.append(f"  {st['so_thu_tu']}. {st['ten_buoc']}: {st['mo_ta'][:600]}")

    # Căn cứ pháp lý
    laws = subgraph.get("can_cu_phap_ly", [])
    if laws:
        lines.append("\n[CĂN CỨ PHÁP LÝ]:")
        for vb in laws:
            lines.append(f"  - {vb['so_hieu']}: {vb['ten']}")

    # Suy luận nhiều bước (2-hop)
    rel_procs = multi_hop.get("thu_tuc_lien_quan_va_lien_thong", [])
    pre_docs = multi_hop.get("giay_to_can_lam_thu_tuc_truoc", [])
    if rel_procs or pre_docs:
        lines.append("\n[SUY LUẬN NHIỀU BƯỚC QUA ĐỒ THỊ (2-HOP)]:")
        for pre in pre_docs:
            lines.append(
                f"  - Giấy tờ '{pre['giay_to_yeu_cau']}' cần làm trước thủ tục "
                f"[{pre['ma_thu_tuc_truoc']}] {pre['ten_thu_tuc_truoc']} "
                f"(Cơ quan: {', '.join(pre.get('co_quan_thuc_hien', []))}; "
                f"Thời hạn: {pre.get('thoi_han', '')[:160]}; Lệ phí: {pre.get('le_phi', '')[:120]}; "
                f"Nguồn: {pre.get('url', '')})"
            )
        for rp in rel_procs:
            lines.append(
                f"  - Quan hệ [{rp['loai_quan_he']}] tới [{rp['ma_thu_tuc']}] {rp['ten_thu_tuc']}: "
                f"{rp.get('ly_do', '')} "
                f"(Cơ quan: {', '.join(rp.get('co_quan_thuc_hien', []))}; "
                f"Căn cứ: {', '.join(rp.get('can_cu_phap_ly', []))}; Nguồn: {rp.get('url', '')})"
            )

    return "\n".join(lines)


def retrieve_graphrag_context(
    question: str,
    top_k_chunks: int = 6,
    max_seed_procedures: int = 2,
    linh_vuc: str | None = None,
) -> dict:
    """
    Bước truy xuất kết hợp (Hybrid Semantic + Neo4j Graph Multi-Hop).
    Tách riêng để cả GraphRAG lẫn hệ thống Multi-Agent (Tuần 6) và bộ đánh giá Recall@K/MRR (Tuần 8) đều dùng chung.
    """
    store = get_vector_store()
    graph = get_neo4j_graph()
    trace: list[str] = []

    # 1. Hybrid Search (Dense Vector + BM25 RRF + Boost)
    hybrid_chunks = store.search_hybrid_rerank(
        query=question,
        top_k=top_k_chunks,
        linh_vuc=linh_vuc,
    )
    max_vec_score = max((c["vector_score"] for c in hybrid_chunks), default=0.0)
    trace.append(
        f"1. Hybrid Search (Vector + BM25 RRF): tìm được {len(hybrid_chunks)} đoạn, "
        f"điểm ngữ nghĩa cao nhất = {max_vec_score:.4f}."
    )

    # Kiểm tra ngoài phạm vi
    if max_vec_score < MIN_VECTOR_SCORE_THRESHOLD:
        trace.append(
            f"2. Chặn ngoài phạm vi: điểm ngữ nghĩa ({max_vec_score:.4f}) < ngưỡng ({MIN_VECTOR_SCORE_THRESHOLD})."
        )
        return {
            "out_of_scope": True,
            "max_vector_score": max_vec_score,
            "seed_codes": [],
            "retrieved_procedure_codes": [],
            "hybrid_chunks": hybrid_chunks,
            "subgraphs": [],
            "multi_hop_info": [],
            "context_text": "",
            "sources": [],
            "legal_bases": [],
            "reasoning_trace": trace,
        }

    # 2. Chọn các thủ tục hạt giống (Seed Procedures) từ Hybrid Search + Neo4j Fulltext
    proc_scores: dict[str, float] = {}
    for c in hybrid_chunks:
        code = c["ma_thu_tuc"]
        proc_scores[code] = proc_scores.get(code, 0.0) + c["score"]

    # Bổ sung tín hiệu từ Neo4j Fulltext Index
    try:
        ft_hits = graph.search_fulltext(question, limit=3)
        for rank, hit in enumerate(ft_hits, start=1):
            code = hit["ma_thu_tuc"]
            proc_scores[code] = proc_scores.get(code, 0.0) + (0.008 / rank)
        if ft_hits:
            trace.append(
                "2. Neo4j Fulltext Index bổ sung ứng viên: "
                + ", ".join(f"{h['ma_thu_tuc']}" for h in ft_hits)
            )
    except Exception:
        pass

    ranked_codes = [
        code for code, _ in sorted(proc_scores.items(), key=lambda x: x[1], reverse=True)
    ]
    seed_codes = ranked_codes[:max_seed_procedures]
    trace.append(f"3. Chọn thủ tục hạt giống để mở rộng đồ thị Neo4j: {seed_codes}.")

    # 3. Truy vấn Neo4j (1-hop Subgraph + 2-hop Multi-Hop Expansion)
    subgraphs = []
    multi_hop_info = []
    context_sections = []
    sources_map: dict[str, dict] = {}
    legal_set: list[str] = []
    # Ưu tiên xếp hạng: [Seed procedures] -> [2-hop liên thông / kết quả của / liên quan khớp câu hỏi] -> [các mã phụ]
    priority_codes: list[str] = list(seed_codes)
    q_low = question.lower()
    q_words = set(w for w in q_low.split() if len(w) >= 3)

    for ma in seed_codes:
        sg = graph.get_procedure_subgraph(ma)
        if not sg:
            continue
        mh = graph.get_multi_hop_related(ma)
        subgraphs.append(sg)
        multi_hop_info.append(mh)

        context_sections.append(_format_subgraph_for_llm(sg, mh, question))
        sources_map[ma] = {
            "ma_thu_tuc": ma,
            "ten_thu_tuc": sg["ten_thu_tuc"],
            "url": sg["url"],
        }
        for vb in sg.get("can_cu_phap_ly", []):
            if vb["so_hieu"] not in legal_set:
                legal_set.append(vb["so_hieu"])

        # Ghi nhận các thủ tục mở rộng qua quan hệ 2-hop ngay sau seed để tăng Recall@5 trên câu hỏi nhiều bước
        rel_added = []
        for pre in mh.get("giay_to_can_lam_thu_tuc_truoc", []):
            pcode = pre["ma_thu_tuc_truoc"]
            if pcode not in priority_codes:
                priority_codes.append(pcode)
            rel_added.append(f"{pcode} (LA_KET_QUA_CUA)")
            sources_map.setdefault(
                pcode,
                {"ma_thu_tuc": pcode, "ten_thu_tuc": pre["ten_thu_tuc_truoc"], "url": pre["url"]},
            )
        # Sắp xếp các thủ tục liên thông & liên quan theo độ ưu tiên (LIEN_THONG_VOI trước, sau đó khớp từ khóa câu hỏi)
        related_sorted = sorted(
            mh.get("thu_tuc_lien_quan_va_lien_thong", []),
            key=lambda rp: (
                2 if rp["loai_quan_he"] == "LIEN_THONG_VOI" else 0
            ) + sum(1 for w in q_words if w in f"{rp['ten_thu_tuc']} {rp.get('ly_do', '')}".lower()),
            reverse=True,
        )
        for rp in related_sorted:
            rcode = rp["ma_thu_tuc"]
            if rcode not in priority_codes:
                priority_codes.append(rcode)
            rel_added.append(f"{rcode} ({rp['loai_quan_he']})")
            sources_map.setdefault(
                rcode,
                {"ma_thu_tuc": rcode, "ten_thu_tuc": rp["ten_thu_tuc"], "url": rp["url"]},
            )
        if rel_added:
            trace.append(f"4. Suy luận 2-hop từ {ma} mở rộng sang: {', '.join(rel_added[:6])}.")

    expanded_codes: list[str] = list(priority_codes)
    for code in ranked_codes:
        if code not in expanded_codes:
            expanded_codes.append(code)

    # Đưa thêm các đoạn hybrid chunk thuộc thủ tục phụ (nếu chưa có trong seed) để tránh sót ý phụ
    extra_chunks = [c for c in hybrid_chunks if c["ma_thu_tuc"] not in seed_codes][:2]
    if extra_chunks:
        extra_lines = ["=== THÔNG TIN BỔ TRỢ TỪ TÌM KIẾM NGỮ NGHĨA ==="]
        for ec in extra_chunks:
            extra_lines.append(
                f"[{ec['ma_thu_tuc']} - {ec['ten_thu_tuc']}]\n{ec['text'][:900]}\nNguồn: {ec['nguon_url']}"
            )
            sources_map.setdefault(
                ec["ma_thu_tuc"],
                {"ma_thu_tuc": ec["ma_thu_tuc"], "ten_thu_tuc": ec["ten_thu_tuc"], "url": ec["nguon_url"]},
            )
        context_sections.append("\n\n".join(extra_lines))

    return {
        "out_of_scope": False,
        "max_vector_score": max_vec_score,
        "seed_codes": seed_codes,
        "retrieved_procedure_codes": expanded_codes,
        "hybrid_chunks": hybrid_chunks,
        "subgraphs": subgraphs,
        "multi_hop_info": multi_hop_info,
        "context_text": "\n\n" + ("\n\n" + "=" * 60 + "\n\n").join(context_sections),
        "sources": list(sources_map.values()),
        "legal_bases": legal_set,
        "reasoning_trace": trace,
    }


def run_graphrag(
    question: str,
    top_k_chunks: int = 6,
    max_seed_procedures: int = 2,
    linh_vuc: str | None = None,
) -> dict:
    """
    Chạy quy trình GraphRAG hoàn chỉnh:
      Query -> Hybrid Vector+BM25 -> Neo4j 1-hop & 2-hop Multi-Hop -> Gemini LLM sinh câu trả lời có dẫn nguồn.
    """
    t0 = time.perf_counter()
    retrieval = retrieve_graphrag_context(
        question=question,
        top_k_chunks=top_k_chunks,
        max_seed_procedures=max_seed_procedures,
        linh_vuc=linh_vuc,
    )

    if retrieval["out_of_scope"]:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "mode": "graphrag",
            "question": question,
            "answer": OUT_OF_SCOPE_MESSAGE,
            "out_of_scope": True,
            "max_vector_score": retrieval["max_vector_score"],
            "seed_codes": [],
            "retrieved_procedure_codes": [],
            "sources": [],
            "legal_bases": [],
            "reasoning_trace": retrieval["reasoning_trace"],
            "model_used": "none (threshold_blocked)",
            "latency_ms": latency_ms,
        }

    user_prompt = (
        f"NGỮ CẢNH TRI THỨC TỪ GRAPHRAG (ĐỒ THỊ NEO4J + TÌM KIẾM NGỮ NGHĨA):\n"
        f"{retrieval['context_text']}\n\n"
        f"CÂU HỎI CỦA NGƯỜI DÙNG:\n{question}\n\n"
        "Hãy tổng hợp câu trả lời chính xác, rõ ràng (khai thác cả các mối liên kết suy luận nhiều bước "
        "nếu có trong mục SUY LUẬN NHIỀU BƯỚC), nêu đầy đủ Căn cứ pháp lý và dẫn Nguồn URL."
    )

    answer, model_used = generate_text(
        prompt=user_prompt,
        system_instruction=SYSTEM_PROMPT_SYNTHESIS,
        temperature=0.1,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    trace = retrieval["reasoning_trace"] + [
        f"5. Tổng hợp câu trả lời có dẫn nguồn bằng {model_used} ({latency_ms} ms)."
    ]

    return {
        "mode": "graphrag",
        "question": question,
        "answer": answer,
        "out_of_scope": False,
        "max_vector_score": retrieval["max_vector_score"],
        "seed_codes": retrieval["seed_codes"],
        "retrieved_procedure_codes": retrieval["retrieved_procedure_codes"],
        "sources": retrieval["sources"],
        "legal_bases": retrieval["legal_bases"],
        "reasoning_trace": trace,
        "model_used": model_used,
        "latency_ms": latency_ms,
    }
