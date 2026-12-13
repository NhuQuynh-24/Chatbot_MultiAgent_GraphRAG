"""
Kiểm tra chất lượng trích xuất thực thể & quan hệ vào Neo4j trên tập mẫu 10 thủ tục đại diện (PI 3.1).
So sánh trực tiếp dữ liệu gốc từ Cổng Dịch vụ công Quốc gia (data/raw/details/*.json)
với các nút & quan hệ đã nạp trong Đồ thị tri thức Neo4j.
"""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from src.graphrag.neo4j_client import get_neo4j_graph

SAMPLE_CODES = [
    "1.001193",  # Đăng ký khai sinh
    "1.000894",  # Đăng ký kết hôn
    "1.004873",  # Cấp GXN tình trạng hôn nhân
    "1.000656",  # Đăng ký khai tử
    "1.004884",  # Đăng ký lại khai sinh
    "1.116788",  # Đăng ký thường trú (gộp 4 trường hợp)
    "1.116789",  # Đăng ký tạm trú (gộp 3 trường hợp)
    "1.010041",  # Xác nhận thông tin về cư trú
    "3.000722",  # Liên thông khai sinh - thường trú - BHYT
    "2.002913",  # Liên thông khai tử - xóa thường trú
]


def main() -> None:
    graph = get_neo4j_graph()
    raw_dir = ROOT_DIR / "data" / "raw" / "details"

    rows = []
    totals = {"raw_docs": 0, "kg_docs": 0, "raw_laws": 0, "kg_laws": 0, "raw_steps": 0, "kg_steps": 0}

    for code in SAMPLE_CODES:
        raw = json.loads((raw_dir / f"{code}.json").read_text(encoding="utf-8"))["api_data"]
        sg = graph.get_procedure_subgraph(code)
        assert sg is not None, f"Thiếu thủ tục {code} trong Neo4j!"

        raw_docs = sum(
            1
            for c in (raw.get("executionCases") or [])
            for pc in (c.get("profileComponents") or [])
            if (pc.get("name") or "").strip()
        )
        raw_laws = len({
            (lb.get("code") or lb.get("name") or "").strip()
            for lb in (raw.get("legalBasisesDetails") or [])
            if (lb.get("code") or lb.get("name") or "").strip()
        })
        kg_docs = len(sg["thanh_phan_ho_so"])
        kg_laws = len(sg["can_cu_phap_ly"])
        kg_steps = len(sg["trinh_tu_thuc_hien"])
        kg_conds = len(sg["dieu_kien"])
        kg_agencies = len(sg["co_quan_thuc_hien"])

        totals["raw_docs"] += raw_docs
        totals["kg_docs"] += kg_docs
        totals["raw_laws"] += raw_laws
        totals["kg_laws"] += kg_laws
        totals["kg_steps"] += kg_steps

        doc_recall = min(kg_docs, raw_docs) / raw_docs if raw_docs else 1.0
        law_recall = min(kg_laws, raw_laws) / raw_laws if raw_laws else 1.0

        rows.append({
            "ma_thu_tuc": code,
            "ten": sg["ten_thu_tuc"],
            "raw_docs": raw_docs,
            "kg_docs": kg_docs,
            "doc_match_rate": round(doc_recall * 100, 1),
            "raw_laws": raw_laws,
            "kg_laws": kg_laws,
            "law_match_rate": round(law_recall * 100, 1),
            "kg_steps": kg_steps,
            "kg_conds": kg_conds,
            "kg_agencies": kg_agencies,
        })

    out_path = ROOT_DIR / "data" / "eval" / "extraction_quality_sample10.json"
    out_path.write_text(json.dumps({"sample": rows, "totals": totals}, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== KIỂM TRA CHẤT LƯỢNG TRÍCH XUẤT TRÊN TẬP MẪU 10 THỦ TỤC (PI 3.1) ===")
    for r in rows:
        print(
            f"  {r['ma_thu_tuc']} | Giấy tờ: {r['kg_docs']}/{r['raw_docs']} ({r['doc_match_rate']}%) | "
            f"Văn bản PL: {r['kg_laws']}/{r['raw_laws']} ({r['law_match_rate']}%) | "
            f"Bước: {r['kg_steps']} | Điều kiện: {r['kg_conds']} | Cơ quan: {r['kg_agencies']}"
        )
    overall_doc = totals["kg_docs"] / max(totals["raw_docs"], 1) * 100
    overall_law = totals["kg_laws"] / max(totals["raw_laws"], 1) * 100
    print(f"\nTỔNG MẪU 10 THỦ TỤC -> Khớp Giấy tờ: {totals['kg_docs']}/{totals['raw_docs']} ({overall_doc:.1f}%) | Khớp Văn bản PL: {totals['kg_laws']}/{totals['raw_laws']} ({overall_law:.1f}%)")


if __name__ == "__main__":
    main()
