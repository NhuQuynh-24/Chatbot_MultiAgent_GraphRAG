"""
Tạo chỉ mục tìm kiếm ngữ nghĩa (Vector Index) bằng Gemini Embedding (gemini-embedding-001)
cho toàn bộ 49 thủ tục Hộ tịch & Cư trú (PI 2.3 & PI 3.2).

Chiến lược chia đoạn (Structure-aware Chunking):
  Mỗi thủ tục được chia thành các đoạn có cấu trúc theo ngữ nghĩa hành chính:
    - overview  : Thông tin chung, cơ quan, thời hạn, lệ phí, kết quả, căn cứ pháp lý
    - documents : Thành phần hồ sơ theo từng trường hợp áp dụng
    - steps     : Trình tự thực hiện từng bước
    - conditions: Yêu cầu, điều kiện và các thủ tục liên quan / liên thông
Lưu ra data/processed/vector_index/chunks.json và embeddings.npy (chuẩn hóa L2).
"""

import json
import sys
import time
from pathlib import Path
import numpy as np
from google import genai

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from src.config import (
    GOOGLE_API_KEY,
    GEMINI_EMBEDDING_MODEL,
    PROCEDURES_JSON_PATH,
    VECTOR_INDEX_DIR,
)


def build_chunks(procedures: list[dict]) -> list[dict]:
    chunks: list[dict] = []

    for p in procedures:
        ma = p["ma_thu_tuc"]
        ten = p["ten_thu_tuc"]
        linh_vuc = p["linh_vuc"]
        url = p["nguon_du_lieu"]["url"]
        co_quan = ", ".join(c["ten"] for c in p.get("co_quan_thuc_hien", []))
        can_cu = [f"{lb['so_hieu']} ({lb['ten']})" for lb in p.get("can_cu_phap_ly", [])]
        can_cu_short = "; ".join(lb["so_hieu"] for lb in p.get("can_cu_phap_ly", []))

        base_meta = {
            "ma_thu_tuc": ma,
            "ten_thu_tuc": ten,
            "linh_vuc": linh_vuc,
            "co_quan_thuc_hien": co_quan,
            "nguon_url": url,
            "can_cu_phap_ly": can_cu_short,
        }

        # 1. Chunk Tổng quan (overview)
        ket_qua = "; ".join(r["ten"] for r in p.get("ket_qua_giai_quyet", []))
        overview_text = (
            f"Thủ tục: {ten} (Mã: {ma})\n"
            f"Lĩnh vực: {linh_vuc}\n"
            f"Cơ quan thực hiện: {co_quan}\n"
            f"Đối tượng thực hiện: {', '.join(p.get('doi_tuong_thuc_hien', []))}\n"
            f"Hình thức nộp hồ sơ: {', '.join(p.get('hinh_thuc_nop', []))}\n"
            f"Thời hạn giải quyết: {p.get('thoi_han_giai_quyet', '')}\n"
            f"Lệ phí: {p.get('le_phi', '')}\n"
            f"Kết quả giải quyết: {ket_qua}\n"
            f"Căn cứ pháp lý: {'; '.join(can_cu[:10])}\n"
            f"Nguồn: {url}"
        )
        chunks.append({
            **base_meta,
            "chunk_id": f"{ma}::overview",
            "chunk_type": "overview",
            "text": overview_text,
        })

        # 2. Chunk Thành phần hồ sơ (chia theo từng nhóm trường hợp để tránh quá dài)
        docs_by_case: dict[str, list[dict]] = {}
        for gt in p.get("thanh_phan_ho_so", []):
            case_name = gt.get("truong_hop_ap_dung") or "Hồ sơ chung"
            docs_by_case.setdefault(case_name, []).append(gt)

        for idx, (case_name, docs) in enumerate(docs_by_case.items(), start=1):
            lines = [
                f"Thủ tục: {ten} (Mã: {ma}) — Thành phần hồ sơ",
                f"Trường hợp áp dụng: {case_name}",
            ]
            for d_idx, gt in enumerate(docs, start=1):
                loai_label = "Xuất trình" if gt["loai"] == "xuat_trinh" else "Nộp"
                req_label = "Bắt buộc" if gt["bat_buoc"] else "Theo trường hợp"
                qty = f"Bản chính: {gt['ban_chinh']}, Bản sao: {gt['ban_sao']}"
                lines.append(f"{d_idx}. [{loai_label} | {req_label} | {qty}] {gt['ten']}")
            lines.append(f"Căn cứ pháp lý: {can_cu_short}")
            chunks.append({
                **base_meta,
                "chunk_id": f"{ma}::documents::{idx}",
                "chunk_type": "documents",
                "truong_hop": case_name,
                "text": "\n".join(lines),
            })

        # 3. Chunk Trình tự thực hiện (steps)
        steps = p.get("trinh_tu_thuc_hien", [])
        if steps:
            # Gom tối đa ~2200 ký tự mỗi chunk để giữ trọn ngữ cảnh bước thực hiện
            buf = [f"Thủ tục: {ten} (Mã: {ma}) — Trình tự thực hiện (Cơ quan: {co_quan})"]
            part_no = 1
            for st in steps:
                entry = f"- {st['ten_buoc']}: {st['mo_ta']}"
                if sum(len(x) for x in buf) + len(entry) > 2200 and len(buf) > 1:
                    chunks.append({
                        **base_meta,
                        "chunk_id": f"{ma}::steps::{part_no}",
                        "chunk_type": "steps",
                        "text": "\n".join(buf),
                    })
                    part_no += 1
                    buf = [f"Thủ tục: {ten} (Mã: {ma}) — Trình tự thực hiện (tiếp)"]
                buf.append(entry)
            if len(buf) > 1:
                chunks.append({
                    **base_meta,
                    "chunk_id": f"{ma}::steps::{part_no}",
                    "chunk_type": "steps",
                    "text": "\n".join(buf),
                })

        # 4. Chunk Điều kiện & Thủ tục liên quan (conditions)
        conds = p.get("dieu_kien", [])
        links = p.get("thu_tuc_lien_quan", [])
        if conds or links:
            lines = [f"Thủ tục: {ten} (Mã: {ma}) — Điều kiện thực hiện & Thủ tục liên quan"]
            for c in conds:
                lines.append(f"- Điều kiện ({c['nhom_truong_hop']}): {c['mo_ta']}")
            for lk in links:
                lines.append(f"- {lk['loai_quan_he']} mã {lk['ma_thu_tuc_dich']}: {lk['ly_do']}")
            lines.append(f"Căn cứ pháp lý: {can_cu_short}")
            chunks.append({
                **base_meta,
                "chunk_id": f"{ma}::conditions",
                "chunk_type": "conditions",
                "text": "\n".join(lines),
            })

    return chunks


def embed_all_chunks(chunks: list[dict], batch_size: int = 10) -> np.ndarray:
    if not GOOGLE_API_KEY:
        raise RuntimeError("Thiếu GOOGLE_API_KEY trong file .env")

    client = genai.Client(api_key=GOOGLE_API_KEY)
    vectors: list[list[float]] = []

    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        # Giới hạn độ dài đầu vào embedding để tối ưu hạn mức 30.000 tokens/phút của Free Tier
        texts = [c["text"][:1500] for c in batch]

        for attempt in range(1, 8):
            try:
                resp = client.models.embed_content(
                    model=GEMINI_EMBEDDING_MODEL,
                    contents=texts,
                )
                for emb in resp.embeddings:
                    vectors.append(emb.values)
                break
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg:
                    wait_sec = 32 if attempt <= 2 else 45
                    print(f"  [Rate limit/Retry {attempt}] Đợi {wait_sec}s rồi tiếp tục...")
                    time.sleep(wait_sec)
                else:
                    raise
        else:
            raise RuntimeError(f"Không thể embed batch tại vị trí {start} sau nhiều lần thử.")

        done = min(start + batch_size, total)
        print(f"  [Embedding] {done}/{total} chunks...", flush=True)
        time.sleep(4.0)

    mat = np.array(vectors, dtype=np.float32)
    # Chuẩn hóa L2 để tính Cosine Similarity nhanh bằng tích vô hướng
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return mat / norms


def main() -> None:
    VECTOR_INDEX_DIR.mkdir(parents=True, exist_ok=True)
    procedures = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))
    chunks = build_chunks(procedures)
    print(f"Đã tạo {len(chunks)} chunks từ {len(procedures)} thủ tục. Bắt đầu tính Gemini Embedding ({GEMINI_EMBEDDING_MODEL})...")

    embeddings = embed_all_chunks(chunks)

    (VECTOR_INDEX_DIR / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    np.save(VECTOR_INDEX_DIR / "embeddings.npy", embeddings)

    print(f"\n=== TẠO VECTOR INDEX THÀNH CÔNG ===")
    print(f"  Số chunks : {len(chunks)}")
    print(f"  Kích thước: {embeddings.shape}")
    print(f"  Lưu tại   : {VECTOR_INDEX_DIR}")


if __name__ == "__main__":
    main()
