"""
4 công cụ (Tools) chuẩn Tool Calling cho hệ thống Multi-Agent (PI 2.2 & PI 3.3):
  1. semantic_search_procedures  : Tìm kiếm ngữ nghĩa thủ tục (Hybrid Vector + BM25 RRF)
  2. query_knowledge_graph       : Truy vấn Đồ thị tri thức Neo4j bằng Cypher (1-hop & 2-hop)
  3. check_document_completeness : Đối chiếu giấy tờ người dùng có vs thành phần hồ sơ yêu cầu
  4. lookup_legal_basis          : Tra cứu căn cứ pháp lý và các văn bản / thủ tục liên quan
"""

import json
import re
from typing import Optional
from langchain_core.tools import tool

from src.rag.vector_store import get_vector_store
from src.graphrag.neo4j_client import get_neo4j_graph


# Bảng nhóm từ đồng nghĩa hành chính phổ biến giúp đối chiếu giấy tờ tự nhiên của người dân
DOC_SYNONYM_GROUPS: list[tuple[str, list[str]]] = [
    ("giay_to_tuy_than", ["cccd", "căn cước", "thẻ căn cước", "cmnd", "chứng minh nhân dân", "hộ chiếu", "giấy tờ tùy thân", "định danh điện tử", "vneid"]),
    ("to_khai_cu_tru", ["ct01", "ct02", "tờ khai thay đổi thông tin cư trú", "tờ khai cư trú"]),
    ("to_khai_ho_tich", ["tờ khai đăng ký khai sinh", "tờ khai đăng ký kết hôn", "tờ khai đăng ký khai tử", "tờ khai cấp giấy xác nhận", "tờ khai hộ tịch", "tờ khai theo mẫu", "tờ khai"]),
    ("giay_chung_sinh", ["giấy chứng sinh", "xác nhận việc sinh", "cam đoan về việc sinh"]),
    ("giay_khai_sinh", ["giấy khai sinh", "bản sao khai sinh", "trích lục khai sinh"]),
    ("giay_ket_hon", ["giấy chứng nhận kết hôn", "đăng ký kết hôn", "giấy kết hôn"]),
    ("xac_nhan_hon_nhan", ["xác nhận tình trạng hôn nhân", "giấy độc thân", "chứng nhận độc thân"]),
    ("ly_hon", ["bản án ly hôn", "quyết định ly hôn", "trích lục ghi chú ly hôn", "giấy ly hôn"]),
    ("giay_bao_tu", ["giấy báo tử", "xác nhận việc chết", "giấy khai tử"]),
    ("cho_o_hop_phap", ["sổ đỏ", "sổ hồng", "giấy chứng nhận quyền sử dụng đất", "quyền sở hữu nhà", "chỗ ở hợp pháp", "giấy tờ nhà"]),
    ("hop_dong_thue", ["hợp đồng thuê nhà", "hợp đồng thuê trọ", "hợp đồng mượn nhà", "cho ở nhờ", "thuê, mượn, ở nhờ"]),
    ("dien_tich_binh_quan", ["diện tích nhà ở bình quân", "diện tích nhà ở tối thiểu", "xác nhận diện tích", "mẫu số 02"]),
    ("xac_nhan_cu_tru", ["xác nhận thông tin về cư trú", "mẫu ct07", "ct07", "thông tin về cư trú"]),
    ("uy_quyen", ["giấy ủy quyền", "văn bản ủy quyền"]),
]


def _normalize_str(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _extract_doc_tags(text: str) -> set[str]:
    low = _normalize_str(text)
    tags = set()
    for tag, keywords in DOC_SYNONYM_GROUPS:
        if any(kw in low for kw in keywords):
            tags.add(tag)
    return tags


def _match_user_doc_to_required(user_docs: list[str], required_doc_name: str) -> str | None:
    """Trả về tên giấy tờ người dùng nêu khớp với giấy tờ yêu cầu (hoặc None nếu chưa có)."""
    req_low = _normalize_str(required_doc_name)
    req_tags = _extract_doc_tags(req_low)
    req_tokens = set(re.findall(r"[a-z0-9àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]{2,}", req_low))

    for udoc in user_docs:
        u_low = _normalize_str(udoc)
        if not u_low:
            continue
        # 1. Khớp theo nhóm từ đồng nghĩa hành chính
        u_tags = _extract_doc_tags(u_low)
        if req_tags and u_tags and (req_tags & u_tags):
            return udoc
        # 2. Khớp chuỗi con trực tiếp
        if len(u_low) >= 4 and (u_low in req_low or req_low in u_low):
            return udoc
        # 3. Khớp chồng lấn từ khóa đáng kể (>= 60% số từ của người dùng nằm trong tên giấy tờ yêu cầu)
        u_tokens = set(re.findall(r"[a-z0-9àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]{2,}", u_low))
        u_tokens -= {"giấy", "bản", "chính", "sao", "của", "tôi", "đã", "có", "cần", "và"}
        if len(u_tokens) >= 2 and (len(u_tokens & req_tokens) / len(u_tokens) >= 0.6):
            return udoc
    return None


@tool
def semantic_search_procedures(
    query: str,
    linh_vuc: Optional[str] = None,
    top_k: int = 5,
) -> str:
    """
    Tool 1: Tìm kiếm ngữ nghĩa thủ tục hành chính trong lĩnh vực Hộ tịch và Cư trú
    (kết hợp Vector Embedding + BM25 RRF Reranking).
    Dùng công cụ này trước tiên để xác định đúng mã thủ tục (ma_thu_tuc) và các đoạn thông tin liên quan.

    Args:
        query: Câu hỏi hoặc từ khóa mô tả thủ tục hành chính bằng tiếng Việt tự nhiên.
        linh_vuc: Lọc tùy chọn theo lĩnh vực ('Hộ tịch', 'Cư trú', hoặc để trống để tìm cả hai).
        top_k: Số lượng đoạn kết quả tối đa cần trả về (mặc định 5).
    """
    store = get_vector_store()
    hits = store.search_hybrid_rerank(
        query=query,
        top_k=min(max(top_k, 1), 8),
        linh_vuc=linh_vuc or None,
    )

    # Gom tóm tắt gọn gàng theo thủ tục + đoạn trích
    compact = []
    for h in hits:
        compact.append({
            "ma_thu_tuc": h["ma_thu_tuc"],
            "ten_thu_tuc": h["ten_thu_tuc"],
            "linh_vuc": h["linh_vuc"],
            "chunk_type": h["chunk_type"],
            "vector_score": h["vector_score"],
            "co_quan_thuc_hien": h["co_quan_thuc_hien"],
            "can_cu_phap_ly": h["can_cu_phap_ly"],
            "url": h["nguon_url"],
            "noi_dung": h["text"][:900],
        })

    return json.dumps(
        {"tong_ket_qua": len(compact), "ket_qua": compact},
        ensure_ascii=False,
    )


@tool
def query_knowledge_graph(
    ma_thu_tuc: str,
    query_type: str = "full",
) -> str:
    """
    Tool 2: Truy vấn Đồ thị tri thức Neo4j bằng Cypher cho một thủ tục hành chính cụ thể.
    Hỗ trợ lấy đầy đủ thông tin có cấu trúc (1-hop) và suy luận nhiều bước qua thủ tục liên quan/liên thông (2-hop).

    Args:
        ma_thu_tuc: Mã thủ tục hành chính (ví dụ: '1.001193' cho Đăng ký khai sinh, '1.116788' cho Đăng ký thường trú, '1.000894' cho Đăng ký kết hôn).
        query_type: Loại truy vấn:
            - 'full': Toàn bộ thông tin thủ tục + điều kiện + hồ sơ + bước thực hiện + căn cứ pháp lý + liên kết 2-hop.
            - 'related': Chuyên sâu suy luận nhiều bước (thủ tục liên thông, liên quan, giấy tờ cần làm thủ tục trước).
            - 'steps': Chuyên sâu trình tự thực hiện, nơi nộp, hình thức nộp, thời hạn giải quyết, lệ phí.
            - 'conditions': Chuyên sâu điều kiện áp dụng và danh sách trường hợp hồ sơ bổ sung.
    """
    graph = get_neo4j_graph()
    ma = ma_thu_tuc.strip()
    sg = graph.get_procedure_subgraph(ma)
    if not sg:
        # Thử tìm bằng fulltext nếu agent truyền nhầm tên thay vì mã
        ft = graph.search_fulltext(ma, limit=3)
        if ft:
            ma = ft[0]["ma_thu_tuc"]
            sg = graph.get_procedure_subgraph(ma)
        if not sg:
            return json.dumps(
                {"error": f"Không tìm thấy thủ tục có mã '{ma_thu_tuc}' trong đồ thị Neo4j."},
                ensure_ascii=False,
            )

    mh = graph.get_multi_hop_related(ma)
    qtype = (query_type or "full").strip().lower()

    base = {
        "ma_thu_tuc": sg["ma_thu_tuc"],
        "ten_thu_tuc": sg["ten_thu_tuc"],
        "linh_vuc": sg["linh_vuc"],
        "co_quan_thuc_hien": sg["co_quan_thuc_hien"],
        "hinh_thuc_nop": sg["hinh_thuc_nop"],
        "thoi_han": sg["thoi_han"],
        "le_phi": sg["le_phi"],
        "ket_qua": sg["ket_qua"],
        "url": sg["url"],
        "can_cu_phap_ly": [f"{v['so_hieu']} - {v['ten']}" for v in sg["can_cu_phap_ly"][:12]],
    }

    if qtype == "related":
        payload = {
            **base,
            "suy_luan_nhieu_buoc_2hop": mh,
        }
    elif qtype == "steps":
        payload = {
            **base,
            "trinh_tu_thuc_hien": sg["trinh_tu_thuc_hien"],
            "thu_tuc_lien_thong": [
                r for r in mh["thu_tuc_lien_quan_va_lien_thong"]
                if r["loai_quan_he"] == "LIEN_THONG_VOI"
            ],
        }
    elif qtype == "conditions":
        payload = {
            **base,
            "dieu_kien_va_truong_hop": sg["dieu_kien"],
            "suy_luan_nhieu_buoc_2hop": mh,
        }
    else:
        # 'full': tóm gọn hồ sơ theo nhóm trường hợp để tránh quá dài ngữ cảnh
        grouped_docs: dict[str, list[str]] = {}
        for d in sg["thanh_phan_ho_so"][:40]:
            cname = d.get("truong_hop_ap_dung") or "Hồ sơ chung"
            tag = "Xuất trình" if d["loai"] == "xuat_trinh" else "Nộp"
            note = f" [Kết quả của {d['la_ket_qua_cua_ma']}]" if d.get("la_ket_qua_cua_ma") else ""
            grouped_docs.setdefault(cname, []).append(f"[{tag}] {d['ten']}{note}")
        payload = {
            **base,
            "dieu_kien": [
                {"nhom": c["nhom_truong_hop"], "mo_ta": c["mo_ta"][:500]}
                for c in sg["dieu_kien"] if c["loai"] == "dieu_kien_chung"
            ],
            "thanh_phan_ho_so_theo_truong_hop": grouped_docs,
            "trinh_tu_thuc_hien": [
                {"buoc": s["so_thu_tu"], "ten": s["ten_buoc"], "mo_ta": s["mo_ta"][:450]}
                for s in sg["trinh_tu_thuc_hien"][:8]
            ],
            "suy_luan_nhieu_buoc_2hop": mh,
        }

    return json.dumps(payload, ensure_ascii=False)


@tool
def check_document_completeness(
    ma_thu_tuc: str,
    user_documents: list[str],
    truong_hop: Optional[str] = None,
) -> str:
    """
    Tool 3: Kiểm tra và đối chiếu danh sách giấy tờ người dùng đang có với thành phần hồ sơ yêu cầu
    trong Đồ thị tri thức Neo4j, chỉ ra giấy tờ đã có, giấy tờ còn thiếu, giấy tờ phải xuất trình,
    thủ tục cần làm trước (nếu có) và trường hợp cần hỏi lại người dùng nếu thiếu ngữ cảnh.

    Args:
        ma_thu_tuc: Mã thủ tục hành chính cần kiểm tra hồ sơ (ví dụ '1.000894', '1.116788', '1.001193').
        user_documents: Danh sách tên các giấy tờ người dùng đang có (ví dụ ['CCCD', 'Giấy chứng sinh']).
        truong_hop: Mô tả trường hợp cụ thể của người dùng nếu có (ví dụ 'thuê nhà', 'nhà chính chủ', 'tách hộ', 'bỏ rơi', 'trong nước').
    """
    graph = get_neo4j_graph()
    ma = ma_thu_tuc.strip()
    sg = graph.get_procedure_subgraph(ma)
    if not sg:
        ft = graph.search_fulltext(ma, limit=2)
        if ft:
            ma = ft[0]["ma_thu_tuc"]
            sg = graph.get_procedure_subgraph(ma)
        if not sg:
            return json.dumps(
                {"error": f"Không tìm thấy thủ tục '{ma_thu_tuc}' để kiểm tra hồ sơ."},
                ensure_ascii=False,
            )

    docs = sg.get("thanh_phan_ho_so", [])
    # Nhóm giấy tờ theo trường hợp áp dụng
    grouped: dict[str, list[dict]] = {}
    for d in docs:
        grouped.setdefault(d.get("truong_hop_ap_dung") or "Hồ sơ chung", []).append(d)

    generic_names = {"hồ sơ chung", "* giấy tờ phải nộp:", "* giấy tờ phải xuất trình:", "giấy tờ phải nộp", "giấy tờ phải xuất trình"}
    specific_cases = [k for k in grouped.keys() if k.lower().strip() not in generic_names]

    selected_docs: list[dict] = []
    matched_cases: list[str] = []
    need_clarification_cases: list[str] = []

    if specific_cases:
        if truong_hop and truong_hop.strip():
            th_tokens = set(re.findall(r"[a-z0-9àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]{2,}", truong_hop.lower()))
            scored_cases = []
            for cname in specific_cases:
                c_low = cname.lower()
                hits = sum(1 for tok in th_tokens if tok in c_low)
                if hits > 0:
                    scored_cases.append((hits, cname))
            scored_cases.sort(key=lambda x: x[0], reverse=True)
            if scored_cases:
                top_score = scored_cases[0][0]
                matched_cases = [c for s, c in scored_cases if s >= max(1, top_score - 1)][:3]
                for mc in matched_cases:
                    selected_docs.extend(grouped[mc])
                # Vẫn kèm nhóm chung (nếu có)
                for k, v in grouped.items():
                    if k.lower().strip() in generic_names:
                        selected_docs.extend(v)
            else:
                need_clarification_cases = specific_cases[:8]
                selected_docs = docs[:20]
        else:
            # Người dùng chưa nói rõ trường hợp cho thủ tục nhiều nhánh (VD: Đăng ký thường trú)
            need_clarification_cases = specific_cases[:8]
            # Lấy nhóm phổ biến đầu tiên + nhóm chung để đối chiếu sơ bộ
            for k, v in grouped.items():
                if k.lower().strip() in generic_names:
                    selected_docs.extend(v)
            if not selected_docs and specific_cases:
                selected_docs.extend(grouped[specific_cases[0]])
                matched_cases = [specific_cases[0]]
    else:
        selected_docs = docs
        matched_cases = list(grouped.keys())

    da_co = []
    con_thieu_nop = []
    can_xuat_trinh = []
    bo_sung_co_dieu_kien = []
    thu_tuc_can_lam_truoc = []

    for d in selected_docs:
        matched_user = _match_user_doc_to_required(user_documents or [], d["ten"])
        item = {
            "ten_giay_to": d["ten"],
            "loai": "Xuất trình" if d["loai"] == "xuat_trinh" else "Nộp",
            "ban_chinh": d["ban_chinh"],
            "ban_sao": d["ban_sao"],
            "truong_hop": d["truong_hop_ap_dung"],
        }
        if d.get("la_ket_qua_cua_ma"):
            item["can_lam_thu_tuc_truoc"] = f"{d['la_ket_qua_cua_ma']} - {d['la_ket_qua_cua_ten']}"
            thu_tuc_can_lam_truoc.append({
                "giay_to": d["ten"],
                "ma_thu_tuc_truoc": d["la_ket_qua_cua_ma"],
                "ten_thu_tuc_truoc": d["la_ket_qua_cua_ten"],
            })

        if matched_user:
            item["khop_voi_nguoi_dung"] = matched_user
            da_co.append(item)
        else:
            if d["loai"] == "xuat_trinh":
                can_xuat_trinh.append(item)
            elif d.get("bat_buoc"):
                con_thieu_nop.append(item)
            else:
                bo_sung_co_dieu_kien.append(item)

    # Thêm thông tin thủ tục liên quan từ đồ thị (2-hop)
    mh = graph.get_multi_hop_related(ma)

    result = {
        "ma_thu_tuc": sg["ma_thu_tuc"],
        "ten_thu_tuc": sg["ten_thu_tuc"],
        "co_quan_thuc_hien": sg["co_quan_thuc_hien"],
        "giay_to_nguoi_dung_cung_cap": user_documents,
        "truong_hop_da_chon": matched_cases,
        "can_hoi_lai_de_lam_ro_truong_hop": need_clarification_cases,
        "giay_to_da_co_phu_hop": da_co,
        "giay_to_bat_buoc_con_thieu": con_thieu_nop,
        "giay_to_can_xuat_trinh": can_xuat_trinh,
        "giay_to_bo_sung_tuy_truong_hop": bo_sung_co_dieu_kien[:10],
        "thu_tuc_can_lam_truoc_neu_chua_co_giay_to": thu_tuc_can_lam_truoc,
        "thu_tuc_lien_quan": mh["thu_tuc_lien_quan_va_lien_thong"][:5],
        "can_cu_phap_ly": [f"{v['so_hieu']} - {v['ten']}" for v in sg["can_cu_phap_ly"][:10]],
        "url": sg["url"],
    }
    return json.dumps(result, ensure_ascii=False)


@tool
def lookup_legal_basis(
    ma_thu_tuc: Optional[str] = None,
    so_hieu_van_ban: Optional[str] = None,
    tu_khoa: Optional[str] = None,
) -> str:
    """
    Tool 4: Tra cứu căn cứ pháp lý của một thủ tục hành chính, hoặc tra cứu các thủ tục
    chịu sự điều chỉnh của một văn bản pháp luật (Luật, Nghị định, Thông tư).

    Args:
        ma_thu_tuc: Mã thủ tục hành chính (nếu muốn lấy toàn bộ căn cứ pháp lý của thủ tục đó).
        so_hieu_van_ban: Số hiệu văn bản (ví dụ '116/2026/TT-BCA', '68/2020/QH14', '60/2014/QH13').
        tu_khoa: Từ khóa tìm trong tên văn bản pháp luật (ví dụ 'Luật Hộ tịch', 'lệ phí cư trú').
    """
    graph = get_neo4j_graph()
    rows = graph.lookup_legal_basis(
        ma_thu_tuc=(ma_thu_tuc or "").strip() or None,
        so_hieu=(so_hieu_van_ban or "").strip() or None,
        keyword=(tu_khoa or "").strip() or None,
    )
    return json.dumps(
        {"tong_van_ban": len(rows), "van_ban_phap_ly": rows},
        ensure_ascii=False,
    )


ALL_TOOLS = [
    semantic_search_procedures,
    query_knowledge_graph,
    check_document_completeness,
    lookup_legal_basis,
]

LOOKUP_TOOLS = [
    semantic_search_procedures,
    query_knowledge_graph,
    lookup_legal_basis,
]

DOC_CHECK_TOOLS = [
    semantic_search_procedures,
    query_knowledge_graph,
    check_document_completeness,
    lookup_legal_basis,
]

GUIDE_TOOLS = [
    semantic_search_procedures,
    query_knowledge_graph,
    lookup_legal_basis,
]
