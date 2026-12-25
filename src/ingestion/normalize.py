"""
Chuẩn hóa 49 thủ tục hành chính từ data/raw/details/*.json sang định dạng sạch,
thống nhất tại data/processed/procedures.json để phục vụ nạp Neo4j và Vector Index.
"""

import json
import re
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DETAILS_DIR = ROOT_DIR / "data" / "raw" / "details"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"

SUBMISSION_METHOD_MAP = {
    "DIRECT": "Trực tiếp",
    "ONLINE": "Trực tuyến (Cổng DVCQG / VNeID)",
    "POSTAL": "Dịch vụ bưu chính",
}

TIME_UNIT_MAP = {
    "WORKING_DAY": "ngày làm việc",
    "DAY": "ngày",
    "HOUR": "giờ",
    "OTHER": "",
}

# Quan hệ nghiệp vụ liên kết giữa các thủ tục Hộ tịch & Cư trú (phục vụ suy luận nhiều bước GraphRAG)
CROSS_PROCEDURE_LINKS = [
    ("1.000894", "1.004873", "LIEN_QUAN_DEN", "Đăng ký kết hôn cần Giấy xác nhận tình trạng hôn nhân (nếu không khai thác được dữ liệu điện tử)"),
    ("2.000806", "1.004873", "LIEN_QUAN_DEN", "Đăng ký kết hôn có yếu tố nước ngoài cần giấy tờ chứng minh tình trạng hôn nhân"),
    ("3.000722", "1.001193", "LIEN_THONG_VOI", "Liên thông điện tử tích hợp thủ tục Đăng ký khai sinh cho trẻ dưới 6 tuổi"),
    ("3.000722", "1.116788", "LIEN_THONG_VOI", "Liên thông điện tử tích hợp thủ tục Đăng ký thường trú cho trẻ dưới 6 tuổi"),
    ("2.002913", "1.000656", "LIEN_THONG_VOI", "Liên thông điện tử tích hợp thủ tục Đăng ký khai tử"),
    ("2.002913", "1.116788", "LIEN_THONG_VOI", "Liên thông điện tử tích hợp Xóa đăng ký thường trú thuộc mã 1.116788"),
    ("1.116788", "1.013314", "LIEN_QUAN_DEN", "Đăng ký thường trú vào chỗ ở thuê, mượn, ở nhờ cần xác nhận diện tích nhà ở bình quân tối thiểu"),
    ("1.116788", "1.013313", "LIEN_QUAN_DEN", "Đăng ký thường trú trên phương tiện lưu động cần xác nhận nơi thường xuyên đậu, đỗ phương tiện"),
    ("1.116788", "1.001193", "LIEN_QUAN_DEN", "Đăng ký thường trú về ở với cha, mẹ hoặc con cần chứng minh quan hệ nhân thân (Giấy khai sinh)"),
    ("1.116788", "1.000894", "LIEN_QUAN_DEN", "Đăng ký thường trú về ở với vợ/chồng cần chứng minh quan hệ vợ chồng (Giấy chứng nhận kết hôn)"),
    ("1.116789", "1.013313", "LIEN_QUAN_DEN", "Đăng ký tạm trú trên phương tiện lưu động cần xác nhận nơi đậu, đỗ phương tiện"),
    ("1.000689", "1.001193", "LIEN_QUAN_DEN", "Kết hợp đồng thời Đăng ký khai sinh và Đăng ký nhận cha, mẹ, con"),
    ("1.000689", "1.001022", "LIEN_QUAN_DEN", "Kết hợp đồng thời Đăng ký khai sinh và Đăng ký nhận cha, mẹ, con"),
    ("1.004884", "2.000635", "LIEN_QUAN_DEN", "Nếu sổ hộ tịch còn lưu bản gốc thì xin Cấp bản sao trích lục thay vì Đăng ký lại khai sinh"),
    ("1.004746", "2.000635", "LIEN_QUAN_DEN", "Nếu sổ hộ tịch còn lưu bản gốc thì xin Cấp bản sao trích lục thay vì Đăng ký lại kết hôn"),
    ("1.010041", "1.116788", "LIEN_QUAN_DEN", "Xác nhận thông tin về cư trú (mẫu CT07) xác nhận thông tin thường trú/tạm trú đã đăng ký"),
    ("1.010041", "1.116789", "LIEN_QUAN_DEN", "Xác nhận thông tin về cư trú (mẫu CT07) xác nhận thông tin tạm trú hiện tại"),
    ("1.010040", "1.116788", "LIEN_QUAN_DEN", "Dành cho người chưa đủ điều kiện đăng ký thường trú"),
    ("1.010040", "1.116789", "LIEN_QUAN_DEN", "Dành cho người chưa đủ điều kiện đăng ký tạm trú"),
]


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    lines = [re.sub(r" {2,}", " ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned.strip()


def normalize_agency_name(name: str) -> str:
    n = clean_text(name).rstrip(".")
    low = n.lower()
    if low in ("công an xã", "công an cấp xã"):
        return "Công an cấp xã"
    if low in ("ủy ban nhân dân cấp xã", "ubnd cấp xã", "ủy ban nhân dân xã, phường, thị trấn"):
        return "Ủy ban nhân dân cấp xã"
    if "sở tư pháp" in low:
        return "Sở Tư pháp"
    if low == "phòng tư pháp":
        return "Phòng Tư pháp"
    return n


def infer_doc_type(case_name: str, doc_name: str) -> str:
    combined = f"{case_name} {doc_name}".lower()
    if "xuất trình" in combined:
        return "xuat_trinh"
    return "nop"


def infer_document_source_procedure(doc_name: str, current_code: str) -> str | None:
    low = doc_name.lower()
    if "xác nhận tình trạng hôn nhân" in low and current_code != "1.004873":
        return "1.004873"
    if "xác nhận thông tin về cư trú" in low and current_code != "1.010041":
        return "1.010041"
    if ("diện tích nhà ở bình quân" in low or "diện tích nhà ở tối thiểu" in low) and current_code != "1.013314":
        return "1.013314"
    if "nơi thường xuyên đậu, đỗ" in low and current_code != "1.013313":
        return "1.013313"
    return None


def parse_steps(execution_steps: list[dict]) -> list[dict]:
    steps = []
    idx = 1
    for item in execution_steps or []:
        case_title = clean_text(item.get("name"))
        desc = clean_text(item.get("description"))
        if not desc and not case_title:
            continue
        # Tách các "Bước 1:", "Bước 2:" nếu nằm trong cùng một chuỗi mô tả
        parts = re.split(r"(?=(?:^|\n)[-\s•*]*Bước\s+\d+\s*[:.])", desc)
        parts = [p.strip(" -\t\n") for p in parts if p.strip()]
        if len(parts) > 1:
            for part in parts:
                first_line = part.split("\n")[0][:120]
                step_title = f"{case_title} — {first_line}" if case_title else first_line
                steps.append({
                    "so_thu_tu": idx,
                    "nhom_truong_hop": case_title or "Chung",
                    "ten_buoc": step_title,
                    "mo_ta": part,
                })
                idx += 1
        else:
            steps.append({
                "so_thu_tu": idx,
                "nhom_truong_hop": case_title or "Chung",
                "ten_buoc": case_title or f"Bước {idx}",
                "mo_ta": desc,
            })
            idx += 1
    return steps


def parse_methods_time_fees(execution_methods: list[dict]) -> tuple[list[str], list[dict], list[dict]]:
    methods = []
    time_details = []
    fees = []
    seen_fees = set()

    for m in execution_methods or []:
        raw_method = m.get("submissionMethod", "")
        method_vn = SUBMISSION_METHOD_MAP.get(raw_method, raw_method)
        if method_vn and method_vn not in methods:
            methods.append(method_vn)

        ptime = m.get("processingTime")
        punit = TIME_UNIT_MAP.get(m.get("processingTimeUnit", ""), "")
        desc = clean_text(m.get("description"))
        time_str = f"{ptime} {punit}".strip() if ptime not in (None, "", "Xem phần mô tả") else ""
        time_details.append({
            "hinh_thuc": method_vn,
            "thoi_han_ngan": time_str or "Xem mô tả",
            "mo_ta": desc,
        })

        for f in m.get("fees") or []:
            val = f.get("value")
            fdesc = clean_text(f.get("description"))
            currency = f.get("currencyName") or "VNĐ"
            key = (val, fdesc)
            if key in seen_fees:
                continue
            seen_fees.add(key)
            if val in (None, 0) and not fdesc:
                fees.append({"muc_phi": 0, "don_vi": currency, "mo_ta": "Miễn phí / Không thu lệ phí"})
            else:
                fees.append({"muc_phi": val or 0, "don_vi": currency, "mo_ta": fdesc or f"{val:,} {currency}"})

    return methods, time_details, fees


def normalize_one(raw_record: dict, links_by_code: dict) -> dict:
    meta = raw_record["catalog_meta"]
    d = raw_record["api_data"]
    code = d.get("code") or meta["ma_thu_tuc"]

    # Cơ quan thực hiện
    agencies = []
    seen_agencies = set()
    for src in (d.get("unitGroupsExecuting") or []) + (d.get("departmentsExecuting") or []):
        name = normalize_agency_name(src.get("name"))
        if name and name.lower() not in seen_agencies:
            seen_agencies.add(name.lower())
            agencies.append({"ten": name, "cap_thuc_hien": "Cấp xã" if "xã" in name.lower() else "Cấp tỉnh / Khác"})
    if not agencies and meta.get("co_quan_thuc_hien"):
        for part in meta["co_quan_thuc_hien"].split(","):
            name = normalize_agency_name(part)
            if name and name.lower() not in seen_agencies:
                seen_agencies.add(name.lower())
                agencies.append({"ten": name, "cap_thuc_hien": "Cấp xã" if "xã" in name.lower() else "Cấp tỉnh / Khác"})

    methods, time_details, fees = parse_methods_time_fees(d.get("executionMethods") or [])
    steps = parse_steps(d.get("executionSteps") or [])

    # Thành phần hồ sơ + Trường hợp áp dụng
    documents = []
    case_groups = []
    for c_idx, case in enumerate(d.get("executionCases") or [], start=1):
        case_name = clean_text(case.get("name")) or "Hồ sơ chung"
        case_doc_ids = []
        for p_idx, pc in enumerate(case.get("profileComponents") or [], start=1):
            doc_name = clean_text(pc.get("name"))
            if not doc_name:
                continue
            doc_id = pc.get("profileComponentId") or f"{code}_doc_{c_idx}_{p_idx}"
            case_doc_ids.append(doc_id)
            doc_type = infer_doc_type(case_name, doc_name)
            documents.append({
                "id": doc_id,
                "ma_giay_to": pc.get("code") or "",
                "ten": doc_name.lstrip("-•* ").strip(),
                "loai": doc_type,
                "bat_buoc": bool(pc.get("required")) or ("bắt buộc" in doc_name.lower()) or (doc_type == "nop" and "trường hợp" not in doc_name.lower() and "nếu" not in doc_name.lower()),
                "ban_chinh": int(pc.get("originalQty") or 0),
                "ban_sao": int(pc.get("copyQty") or 0),
                "co_bieu_mau_dien_tu": bool(pc.get("hasElectronicForm")),
                "truong_hop_ap_dung": case_name,
                "la_ket_qua_cua_thu_tuc": infer_document_source_procedure(doc_name, code),
            })
        case_groups.append({
            "id": f"{code}_case_{c_idx}",
            "ten_truong_hop": case_name,
            "giay_to_ids": case_doc_ids,
        })

    # Điều kiện thực hiện
    req_text = clean_text(d.get("requirementsAndConditions") or d.get("description"))
    conditions = []
    if req_text and req_text.lower() not in ("không", "không có", "không có thông tin"):
        # Tách theo mục a), b), c) hoặc dòng gạch đầu dòng
        cond_blocks = re.split(r"(?=(?:^|\n)[a-z]\)\s)", req_text)
        cond_blocks = [b.strip() for b in cond_blocks if b.strip()]
        for idx, block in enumerate(cond_blocks, start=1):
            first_line = block.split("\n")[0]
            conditions.append({
                "id": f"{code}_cond_{idx}",
                "nhom_truong_hop": first_line[:120] if len(cond_blocks) > 1 else "Điều kiện chung",
                "mo_ta": block,
            })

    # Căn cứ pháp lý
    legal_bases = []
    seen_laws = set()
    for lb in d.get("legalBasisesDetails") or []:
        so_hieu = clean_text(lb.get("code"))
        ten_vb = clean_text(lb.get("name"))
        key = so_hieu or ten_vb
        if not key or key in seen_laws:
            continue
        seen_laws.add(key)
        legal_bases.append({
            "id": lb.get("id") or key,
            "so_hieu": so_hieu or "Chưa có số hiệu",
            "ten": ten_vb,
        })
    legal_bases.sort(key=lambda x: (x.get("so_hieu", ""), x.get("ten", "")))

    # Kết quả giải quyết
    results = sorted(
        [
            {"ma_ket_qua": r.get("code") or "", "ten": clean_text(r.get("name"))}
            for r in (d.get("resultsDetails") or [])
            if clean_text(r.get("name"))
        ],
        key=lambda x: (x.get("ma_ket_qua", ""), x.get("ten", "")),
    )

    # Đối tượng thực hiện
    subjects = [
        clean_text(s.get("name"))
        for s in (d.get("subjectTypesDetails") or [])
        if clean_text(s.get("name"))
    ]

    # Tóm tắt thời hạn & lệ phí dạng chuỗi dễ đọc cho LLM
    thoi_han_text = "; ".join(
        f"{t['hinh_thuc']}: {t['mo_ta'] or t['thoi_han_ngan']}" for t in time_details
    )
    le_phi_text = "; ".join(f["mo_ta"] for f in fees) if fees else "Xem quy định / Miễn phí"

    return {
        "ma_thu_tuc": code,
        "uuid": d.get("id") or "",
        "ten_thu_tuc": clean_text(d.get("name") or meta["ten_thu_tuc"]),
        "linh_vuc": meta["linh_vuc"],
        "so_quyet_dinh": clean_text(d.get("decisionNo")),
        "co_quan_ban_hanh": clean_text(d.get("departmentPromulgateName") or meta.get("co_quan_ban_hanh")),
        "co_quan_thuc_hien": agencies,
        "doi_tuong_thuc_hien": subjects,
        "hinh_thuc_nop": methods,
        "thoi_han_giai_quyet": thoi_han_text,
        "thoi_han_chi_tiet": time_details,
        "le_phi": le_phi_text,
        "le_phi_chi_tiet": fees,
        "dieu_kien": conditions,
        "truong_hop_ho_so": case_groups,
        "thanh_phan_ho_so": documents,
        "trinh_tu_thuc_hien": steps,
        "ket_qua_giai_quyet": results,
        "can_cu_phap_ly": legal_bases,
        "thu_tuc_lien_quan": links_by_code.get(code, []),
        "ghi_chu": clean_text(d.get("note")),
        "nguon_du_lieu": {
            "ten_nguon": "Cổng Dịch vụ công Quốc gia",
            "url": meta["url"],
            "ngay_thu_thap": "2026-11-28",
            "ngay_cap_nhat_cong": d.get("updatedAt") or "",
        },
    }


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    links_by_code: dict[str, list[dict]] = {}
    for src, dst, rel_type, reason in CROSS_PROCEDURE_LINKS:
        links_by_code.setdefault(src, []).append({
            "ma_thu_tuc_dich": dst,
            "loai_quan_he": rel_type,
            "ly_do": reason,
        })

    files = sorted(DETAILS_DIR.glob("*.json"))
    procedures = []
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        procedures.append(normalize_one(raw, links_by_code))

    # Sắp xếp theo lĩnh vực rồi mã thủ tục
    domain_order = {"Hộ tịch": 1, "Cư trú": 2, "Liên thông Hộ tịch - Cư trú": 3}
    procedures.sort(key=lambda x: (domain_order.get(x["linh_vuc"], 9), x["ma_thu_tuc"]))

    # Thống kê toàn bộ bộ dữ liệu
    domain_counts = Counter(p["linh_vuc"] for p in procedures)
    unique_laws = {}
    unique_agencies = set()
    total_docs = 0
    total_steps = 0
    total_conds = 0
    total_links = 0

    for p in procedures:
        total_docs += len(p["thanh_phan_ho_so"])
        total_steps += len(p["trinh_tu_thuc_hien"])
        total_conds += len(p["dieu_kien"])
        total_links += len(p["thu_tuc_lien_quan"])
        for a in p["co_quan_thuc_hien"]:
            unique_agencies.add(a["ten"])
        for lb in p["can_cu_phap_ly"]:
            unique_laws[lb["so_hieu"]] = lb["ten"]

    stats = {
        "tong_so_thu_tuc": len(procedures),
        "phan_bo_linh_vuc": dict(domain_counts),
        "tong_thanh_phan_ho_so": total_docs,
        "tong_buoc_thuc_hien": total_steps,
        "tong_dieu_kien": total_conds,
        "so_van_ban_phap_ly_duy_nhat": len(unique_laws),
        "so_co_quan_thuc_hien_duy_nhat": len(unique_agencies),
        "so_lien_ket_cheo_thu_tuc": total_links,
        "danh_sach_co_quan": sorted(unique_agencies),
    }

    (PROCESSED_DIR / "procedures.json").write_text(
        json.dumps(procedures, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (PROCESSED_DIR / "legal_documents.json").write_text(
        json.dumps(
            [{"so_hieu": k, "ten": v} for k, v in sorted(unique_laws.items())],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (PROCESSED_DIR / "dataset_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=== CHUẨN HÓA DỮ LIỆU HOÀN TẤT ===")
    for k, v in stats.items():
        if k != "danh_sach_co_quan":
            print(f"  {k}: {v}")
    print(f"  co_quan: {stats['danh_sach_co_quan']}")


if __name__ == "__main__":
    main()
