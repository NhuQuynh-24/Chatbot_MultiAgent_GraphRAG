"""
Lệnh tự động kéo dữ liệu & đồng bộ pháp luật mới nhất từ Cổng Dịch vụ công Quốc gia
(dichvucong.gov.vn) vào hệ thống GraphRAG (JSON + Vector Index tăng dần + Neo4j).

Cách chạy CLI 1 dòng:
  python -m src.ingestion.sync_dvcqg
  python -m src.ingestion.sync_dvcqg --dry-run
  python -m src.ingestion.sync_dvcqg --force

Hỗ trợ gọi trực tiếp từ CLI, từ trang Quản trị (Admin) hoặc từ bộ lập lịch nền (Scheduler).
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.api.db import (
    create_sync_run,
    finish_sync_run,
    get_sync_settings,
    init_db,
    mark_sync_schedule_ran,
)
from src.config import PROCESSED_DIR, PROCEDURES_JSON_PATH, VECTOR_INDEX_DIR
from src.ingestion.build_vector_index import build_chunks, embed_all_chunks
from src.ingestion.fetch_dvcqg import CATALOG_PATH, DETAILS_DIR, fetch_procedure_detail
from src.ingestion.load_neo4j import load_graph
from src.ingestion.normalize import CROSS_PROCEDURE_LINKS, normalize_one
from src.rag.vector_store import get_vector_store

# Khóa chống chạy chồng chéo 2 tiến trình đồng bộ cùng lúc
_SYNC_LOCK = threading.Lock()

# Trạng thái tiến trình trực tiếp cho giao diện Admin theo dõi
_SYNC_PROGRESS: dict[str, Any] = {
    "running": False,
    "run_id": None,
    "stage": "idle",
    "current": 0,
    "total": 0,
    "message": "Sẵn sàng kiểm tra và đồng bộ dữ liệu từ Cổng DVCQG.",
    "started_at": None,
}

# Hàng đợi tác vụ giao cho Collector Agent chạy tại IP Việt Nam (nếu đang Online)
_COLLECTOR_JOB_LOCK = threading.Lock()
_ACTIVE_COLLECTOR_JOB: dict[str, Any] | None = None
_COLLECTOR_JOB_TIMEOUT_SEC = 240

# Các trường cốt lõi dùng để phát hiện thay đổi nghiệp vụ/pháp lý của một thủ tục
_DIFF_FIELDS: list[tuple[str, str]] = [
    ("ten_thu_tuc", "Tên thủ tục"),
    ("linh_vuc", "Lĩnh vực"),
    ("co_quan_thuc_hien", "Cơ quan thực hiện"),
    ("hinh_thuc_nop", "Hình thức nộp"),
    ("thoi_han_giai_quyet", "Thời hạn giải quyết"),
    ("le_phi", "Lệ phí"),
    ("ket_qua_giai_quyet", "Kết quả giải quyết"),
    ("thanh_phan_ho_so", "Thành phần hồ sơ"),
    ("trinh_tu_thuc_hien", "Trình tự thực hiện"),
    ("dieu_kien", "Điều kiện thực hiện"),
    ("can_cu_phap_ly", "Căn cứ pháp lý"),
]


def _check_collector_job_timeout() -> None:
    """Tự giải phóng job nếu Collector Agent tại VN mất kết nối quá 4 phút giữa chừng."""
    global _ACTIVE_COLLECTOR_JOB
    with _COLLECTOR_JOB_LOCK:
        if not _ACTIVE_COLLECTOR_JOB:
            return
        age = time.monotonic() - float(_ACTIVE_COLLECTOR_JOB.get("created_mono", 0))
        if age <= _COLLECTOR_JOB_TIMEOUT_SEC:
            return
        stale = _ACTIVE_COLLECTOR_JOB
        _ACTIVE_COLLECTOR_JOB = None

    finish_sync_run(
        run_id=stale["run_id"],
        status="failed",
        finished_at=datetime.now(timezone.utc).isoformat(),
        duration_ms=round(age * 1000, 1),
        total_checked=0,
        fetched_ok=0,
        failed_count=0,
        changed_count=0,
        reembedded_chunks=0,
        neo4j_reloaded=False,
        changed_details=[],
        failed_details=[],
        summary="Collector Agent Việt Nam quá thời gian phản hồi (máy VN có thể đã tắt hoặc mất mạng).",
        error_message="Collector job timed out",
    )
    _set_progress(
        running=False,
        stage="error",
        message="Collector Agent Việt Nam quá thời gian phản hồi. Hãy kiểm tra lại cửa sổ Collector trên máy tính.",
    )


def get_live_sync_progress() -> dict[str, Any]:
    _check_collector_job_timeout()
    return dict(_SYNC_PROGRESS)


def is_sync_running() -> bool:
    _check_collector_job_timeout()
    return bool(_SYNC_PROGRESS.get("running"))


def enqueue_collector_job(
    *,
    trigger_type: str = "manual",
    triggered_by: str = "system",
    dry_run: bool = False,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """Đẩy tác vụ đồng bộ vào hàng đợi để Collector Agent đang Online tại Việt Nam nhận chạy."""
    global _ACTIVE_COLLECTOR_JOB
    init_db()
    _check_collector_job_timeout()

    with _COLLECTOR_JOB_LOCK:
        if _ACTIVE_COLLECTOR_JOB is not None or _SYNC_PROGRESS.get("running"):
            raise RuntimeError("Hệ thống đang chạy một phiên đồng bộ khác. Vui lòng đợi hoàn tất.")

        started_iso = datetime.now(timezone.utc).isoformat()
        run_id = create_sync_run(
            trigger_type=trigger_type,
            triggered_by=triggered_by,
            dry_run=dry_run,
            force_rebuild=force_rebuild,
            started_at=started_iso,
        )
        settings = get_sync_settings()
        host_label = settings.get("collector_host") or "máy Việt Nam"
        _ACTIVE_COLLECTOR_JOB = {
            "run_id": run_id,
            "trigger_type": trigger_type,
            "triggered_by": triggered_by,
            "dry_run": bool(dry_run),
            "force_rebuild": bool(force_rebuild),
            "started_at": started_iso,
            "created_mono": time.monotonic(),
            "claimed": False,
        }

    _set_progress(
        running=True,
        run_id=run_id,
        stage="starting",
        current=0,
        total=0,
        message=f"Đã giao việc cho Collector Agent Việt Nam ({host_label}) — đang chờ kéo dữ liệu từ dichvucong.gov.vn...",
        started_at=started_iso,
    )
    return get_live_sync_progress()


def claim_pending_collector_job(host: str = "") -> dict[str, Any] | None:
    """Collector Agent gọi định kỳ để nhận job mới nhất (nếu có)."""
    _check_collector_job_timeout()
    with _COLLECTOR_JOB_LOCK:
        if not _ACTIVE_COLLECTOR_JOB or _ACTIVE_COLLECTOR_JOB.get("claimed"):
            return None
        _ACTIVE_COLLECTOR_JOB["claimed"] = True
        _ACTIVE_COLLECTOR_JOB["created_mono"] = time.monotonic()
        job = dict(_ACTIVE_COLLECTOR_JOB)
    _set_progress(
        stage="fetching",
        message=f"Collector Việt Nam ({host or 'VN'}) đang kéo danh sách thủ tục từ Cổng DVCQG...",
    )
    return job


def update_collector_job_progress(
    *,
    run_id: str,
    current: int,
    total: int,
    message: str,
    stage: str = "fetching",
) -> None:
    with _COLLECTOR_JOB_LOCK:
        if not _ACTIVE_COLLECTOR_JOB or _ACTIVE_COLLECTOR_JOB.get("run_id") != run_id:
            return
        _ACTIVE_COLLECTOR_JOB["created_mono"] = time.monotonic()
    _set_progress(stage=stage, current=current, total=total, message=message)


def fail_collector_job(*, run_id: str, error_message: str) -> dict[str, Any]:
    global _ACTIVE_COLLECTOR_JOB
    with _COLLECTOR_JOB_LOCK:
        job = _ACTIVE_COLLECTOR_JOB if (_ACTIVE_COLLECTOR_JOB and _ACTIVE_COLLECTOR_JOB.get("run_id") == run_id) else None
        if job:
            _ACTIVE_COLLECTOR_JOB = None

    elapsed_ms = round((time.monotonic() - float(job["created_mono"])) * 1000, 1) if job else 0.0
    rec = finish_sync_run(
        run_id=run_id,
        status="failed",
        finished_at=datetime.now(timezone.utc).isoformat(),
        duration_ms=elapsed_ms,
        total_checked=0,
        fetched_ok=0,
        failed_count=0,
        changed_count=0,
        reembedded_chunks=0,
        neo4j_reloaded=False,
        changed_details=[],
        failed_details=[],
        summary=f"Collector Việt Nam báo lỗi: {error_message[:180]}",
        error_message=error_message,
    )
    _set_progress(running=False, stage="error", message=f"Lỗi Collector VN: {error_message[:180]}")
    return rec


def apply_collector_submission(
    *,
    run_id: str | None,
    procedures_gz_b64: str,
    total_checked: int,
    fetched_ok: int,
    failed_details: list[dict[str, str]],
    duration_ms: float,
    dry_run: bool = False,
    force_rebuild: bool = False,
    trigger_type: str = "manual",
    triggered_by: str = "vn-collector",
) -> dict[str, Any]:
    """
    Nhận gói procedures đã chuẩn hóa (gzip + base64) từ Collector Agent Việt Nam,
    so sánh diff, cập nhật Vector Index tăng dần + Neo4j và ghi lịch sử xanh trên EC2.
    """
    global _ACTIVE_COLLECTOR_JOB
    init_db()
    if not _SYNC_LOCK.acquire(blocking=False):
        raise RuntimeError("Máy chủ đang xử lý một tiến trình đồng bộ khác.")

    t0 = time.perf_counter()
    job_meta = None
    with _COLLECTOR_JOB_LOCK:
        if _ACTIVE_COLLECTOR_JOB and (not run_id or _ACTIVE_COLLECTOR_JOB.get("run_id") == run_id):
            job_meta = dict(_ACTIVE_COLLECTOR_JOB)

    actual_run_id = run_id or (job_meta["run_id"] if job_meta else None)
    if not actual_run_id:
        actual_run_id = create_sync_run(
            trigger_type=trigger_type,
            triggered_by=triggered_by,
            dry_run=dry_run,
            force_rebuild=force_rebuild,
        )
    else:
        if job_meta:
            dry_run = bool(job_meta["dry_run"])
            force_rebuild = bool(job_meta["force_rebuild"])

    try:
        _set_progress(
            running=True,
            run_id=actual_run_id,
            stage="diffing",
            current=total_checked,
            total=total_checked,
            message="EC2 đã nhận dữ liệu từ Collector Việt Nam — đang đối chiếu thay đổi pháp lý...",
        )
        raw_bytes = gzip.decompress(base64.b64decode(procedures_gz_b64))
        new_procs: list[dict] = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(new_procs, list) or len(new_procs) == 0:
            raise ValueError("Gói dữ liệu gửi từ Collector trống hoặc không hợp lệ.")

        domain_order = {"Hộ tịch": 1, "Cư trú": 2, "Liên thông Hộ tịch - Cư trú": 3}
        new_procs.sort(key=lambda x: (domain_order.get(x.get("linh_vuc", ""), 9), x.get("ma_thu_tuc", "")))

        old_procs: list[dict] = []
        if PROCEDURES_JSON_PATH.exists():
            old_procs = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))

        changed_details = _diff_procedures(old_procs, new_procs)
        changed_count = len(changed_details)

        settings = get_sync_settings()
        do_vector = settings["auto_rebuild_vector"]
        do_neo4j = settings["auto_reload_neo4j"]
        reembedded_chunks = 0
        neo4j_reloaded = False

        if dry_run:
            status = "dry_run"
            if changed_count > 0:
                summary = (
                    f"[Kiểm tra thử · Collector VN] Phát hiện {changed_count}/{total_checked} thủ tục có thay đổi trên Cổng DVCQG "
                    f"(chưa ghi đè dữ liệu)."
                )
            else:
                summary = (
                    f"[Kiểm tra thử · Collector VN] Đã kiểm tra {fetched_ok}/{total_checked} thủ tục — "
                    f"dữ liệu hiện tại đã khớp mới nhất với Cổng DVCQG."
                )
        else:
            should_apply = (changed_count > 0) or force_rebuild
            if should_apply:
                _set_progress(
                    stage="saving",
                    message=f"Đang lưu {len(new_procs)} thủ tục chuẩn hóa (có {changed_count} thủ tục thay đổi)...",
                )
                _write_processed_outputs(new_procs)

                if do_vector:
                    _, reembedded_chunks = _incremental_rebuild_vector_index(
                        new_procs, force_all=force_rebuild
                    )

                if do_neo4j:
                    _set_progress(stage="neo4j", message="Đang đồng bộ lại Đồ thị tri thức Neo4j...")
                    load_graph(reset=True)
                    neo4j_reloaded = True

                status = "partial" if failed_details else "updated"
                summary = (
                    f"[Collector VN] Đã cập nhật {changed_count} thủ tục thay đổi "
                    f"(tải {fetched_ok}/{total_checked}, embed mới {reembedded_chunks} đoạn"
                    f"{', đã nạp lại Neo4j' if neo4j_reloaded else ''})."
                )
            else:
                status = "partial" if failed_details else "no_change"
                summary = (
                    f"[Collector VN] Đã kiểm tra {fetched_ok}/{total_checked} thủ tục từ Cổng DVCQG — "
                    f"không phát hiện thay đổi mới."
                )

        total_dur_ms = float(duration_ms or 0) + round((time.perf_counter() - t0) * 1000, 1)
        finished_iso = datetime.now(timezone.utc).isoformat()
        rec = finish_sync_run(
            run_id=actual_run_id,
            status=status,
            finished_at=finished_iso,
            duration_ms=round(total_dur_ms, 1),
            total_checked=total_checked,
            fetched_ok=fetched_ok,
            failed_count=len(failed_details),
            changed_count=changed_count,
            reembedded_chunks=reembedded_chunks,
            neo4j_reloaded=neo4j_reloaded,
            changed_details=changed_details,
            failed_details=failed_details,
            summary=summary,
            error_message="",
        )
        if not dry_run:
            mark_sync_schedule_ran(finished_iso)

        _set_progress(
            running=False,
            stage="done",
            current=total_checked,
            total=total_checked,
            message=summary,
        )
        return rec
    except Exception as exc:
        err_text = str(exc)
        finish_sync_run(
            run_id=actual_run_id,
            status="failed",
            finished_at=datetime.now(timezone.utc).isoformat(),
            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            total_checked=total_checked,
            fetched_ok=fetched_ok,
            failed_count=len(failed_details),
            changed_count=0,
            reembedded_chunks=0,
            neo4j_reloaded=False,
            changed_details=[],
            failed_details=failed_details,
            summary=f"[Collector VN] Lỗi xử lý gói dữ liệu: {err_text[:180]}",
            error_message=err_text,
        )
        _set_progress(running=False, stage="error", message=f"Lỗi xử lý gói Collector VN: {err_text[:180]}")
        raise
    finally:
        with _COLLECTOR_JOB_LOCK:
            if _ACTIVE_COLLECTOR_JOB and _ACTIVE_COLLECTOR_JOB.get("run_id") == actual_run_id:
                _ACTIVE_COLLECTOR_JOB = None
        _SYNC_LOCK.release()


def _set_progress(
    *,
    running: bool | None = None,
    run_id: str | None = None,
    stage: str | None = None,
    current: int | None = None,
    total: int | None = None,
    message: str | None = None,
    started_at: str | None = None,
) -> None:
    if running is not None:
        _SYNC_PROGRESS["running"] = running
    if run_id is not None:
        _SYNC_PROGRESS["run_id"] = run_id
    if stage is not None:
        _SYNC_PROGRESS["stage"] = stage
    if current is not None:
        _SYNC_PROGRESS["current"] = current
    if total is not None:
        _SYNC_PROGRESS["total"] = total
    if message is not None:
        _SYNC_PROGRESS["message"] = message
    if started_at is not None:
        _SYNC_PROGRESS["started_at"] = started_at


def _build_links_by_code() -> dict[str, list[dict]]:
    links_by_code: dict[str, list[dict]] = {}
    for src, dst, rel_type, reason in CROSS_PROCEDURE_LINKS:
        links_by_code.setdefault(src, []).append(
            {
                "ma_thu_tuc_dich": dst,
                "loai_quan_he": rel_type,
                "ly_do": reason,
            }
        )
    return links_by_code


def _canonical_field(field_key: str, val: Any) -> str:
    """Chuẩn hóa trường trước khi so sánh diff (không báo đổi ảo khi API DVCQG đảo thứ tự mảng)."""
    if isinstance(val, list):
        if field_key == "can_cu_phap_ly":
            val = sorted(
                val,
                key=lambda x: (str((x or {}).get("so_hieu", "")), str((x or {}).get("ten", "")))
                if isinstance(x, dict)
                else str(x),
            )
        elif field_key == "ket_qua_giai_quyet":
            val = sorted(
                val,
                key=lambda x: (str((x or {}).get("ma_ket_qua", "")), str((x or {}).get("ten", "")))
                if isinstance(x, dict)
                else str(x),
            )
        elif field_key == "co_quan_thuc_hien":
            val = sorted(
                val,
                key=lambda x: (str((x or {}).get("ten", "")), str((x or {}).get("cap_thuc_hien", "")))
                if isinstance(x, dict)
                else str(x),
            )
        elif field_key == "hinh_thuc_nop":
            val = sorted(str(x) for x in val)
    return json.dumps(val, ensure_ascii=False, sort_keys=True)


def _diff_procedures(
    old_procs: list[dict],
    new_procs: list[dict],
) -> list[dict[str, Any]]:
    old_map = {p["ma_thu_tuc"]: p for p in old_procs}
    changes: list[dict[str, Any]] = []

    for new_p in new_procs:
        code = new_p["ma_thu_tuc"]
        old_p = old_map.get(code)
        if old_p is None:
            changes.append(
                {
                    "ma_thu_tuc": code,
                    "ten_thu_tuc": new_p.get("ten_thu_tuc", ""),
                    "change_type": "added",
                    "changed_fields": ["Thủ tục mới thêm"],
                }
            )
            continue

        changed_labels: list[str] = []
        for field_key, field_label in _DIFF_FIELDS:
            if _canonical_field(field_key, old_p.get(field_key)) != _canonical_field(
                field_key, new_p.get(field_key)
            ):
                changed_labels.append(field_label)

        if changed_labels:
            changes.append(
                {
                    "ma_thu_tuc": code,
                    "ten_thu_tuc": new_p.get("ten_thu_tuc", ""),
                    "change_type": "updated",
                    "changed_fields": changed_labels,
                }
            )

    return changes


def _incremental_rebuild_vector_index(
    procedures: list[dict],
    force_all: bool = False,
) -> tuple[int, int]:
    """
    Cập nhật Vector Index thông minh (tăng dần):
    Chỉ gọi Gemini Embedding API cho các chunk mới hoặc có nội dung thay đổi;
    tái sử dụng vector cũ cho các chunk không đổi để tiết kiệm quota & thời gian.
    Trả về: (tong_so_chunks, so_chunks_da_embed_moi)
    """
    VECTOR_INDEX_DIR.mkdir(parents=True, exist_ok=True)
    new_chunks = build_chunks(procedures)

    existing_map: dict[str, tuple[str, np.ndarray]] = {}
    chunks_path = VECTOR_INDEX_DIR / "chunks.json"
    emb_path = VECTOR_INDEX_DIR / "embeddings.npy"

    if not force_all and chunks_path.exists() and emb_path.exists():
        try:
            old_chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
            old_embs = np.load(emb_path).astype(np.float32)
            if len(old_chunks) == len(old_embs):
                for c, vec in zip(old_chunks, old_embs):
                    existing_map[c["chunk_id"]] = (c["text"], vec)
        except Exception:
            existing_map = {}

    to_embed_indices: list[int] = []
    to_embed_chunks: list[dict] = []
    reused_vectors: dict[int, np.ndarray] = {}

    for idx, chunk in enumerate(new_chunks):
        prev = existing_map.get(chunk["chunk_id"])
        if prev is not None and prev[0] == chunk["text"]:
            reused_vectors[idx] = prev[1]
        else:
            to_embed_indices.append(idx)
            to_embed_chunks.append(chunk)

    newly_embedded = len(to_embed_chunks)
    if newly_embedded > 0:
        _set_progress(
            stage="vector",
            message=f"Đang tạo embedding cho {newly_embedded}/{len(new_chunks)} đoạn nội dung thay đổi...",
        )
        new_vecs = embed_all_chunks(to_embed_chunks)
        for pos, idx in enumerate(to_embed_indices):
            reused_vectors[idx] = new_vecs[pos]

    mat = np.stack([reused_vectors[i] for i in range(len(new_chunks))], axis=0).astype(np.float32)
    chunks_path.write_text(json.dumps(new_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    np.save(emb_path, mat)

    # Xóa cache VectorStore đang nằm trong RAM để chatbot dùng ngay chỉ mục mới
    get_vector_store.cache_clear()
    return len(new_chunks), newly_embedded


def _write_processed_outputs(procedures: list[dict]) -> None:
    from collections import Counter

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    domain_order = {"Hộ tịch": 1, "Cư trú": 2, "Liên thông Hộ tịch - Cư trú": 3}
    procedures.sort(key=lambda x: (domain_order.get(x["linh_vuc"], 9), x["ma_thu_tuc"]))

    domain_counts = Counter(p["linh_vuc"] for p in procedures)
    unique_laws: dict[str, str] = {}
    unique_agencies: set[str] = set()
    total_docs = total_steps = total_conds = total_links = 0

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

    PROCEDURES_JSON_PATH.write_text(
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


def _fetch_via_relay(relay_url: str, relay_token: str, uuid: str, referer: str, timeout: int = 20) -> dict:
    base = relay_url.split("?")[0].rstrip("/")
    url = f"{base}?action=relay"
    payload = json.dumps({"id": uuid, "referer": referer}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json",
            "X-Sync-Token": relay_token,
            "User-Agent": "Chatbot-TTHC-EC2-Sync/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_export_bundle_from_relay(relay_url: str, relay_token: str, timeout: int = 45) -> dict:
    base = relay_url.split("?")[0].rstrip("/")
    url = f"{base}?action=export&gzip=1"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Sync-Token": relay_token,
            "User-Agent": "Chatbot-TTHC-EC2-Sync/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def test_relay_connection(relay_url: str, relay_token: str) -> dict[str, Any]:
    """Kiểm tra kết nối từ AWS EC2 -> Service Tenten VN -> dichvucong.gov.vn."""
    base = relay_url.split("?")[0].rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("URL Service Tenten phải bắt đầu bằng https:// hoặc http://")

    # 1. Gọi health&test_dvcqg=1 trên Tenten
    health_req = urllib.request.Request(
        f"{base}?action=health&test_dvcqg=1",
        method="GET",
        headers={"Accept": "application/json", "User-Agent": "Chatbot-TTHC-EC2-Sync/1.0"},
    )
    with urllib.request.urlopen(health_req, timeout=20) as resp:
        health_data = json.loads(resp.read().decode("utf-8"))

    # 2. Kiểm tra X-Sync-Token bằng cách gọi action=history
    token_ok = False
    token_err = ""
    if relay_token:
        try:
            auth_req = urllib.request.Request(
                f"{base}?action=history",
                method="GET",
                headers={
                    "Accept": "application/json",
                    "X-Sync-Token": relay_token,
                    "User-Agent": "Chatbot-TTHC-EC2-Sync/1.0",
                },
            )
            with urllib.request.urlopen(auth_req, timeout=15) as resp:
                h_data = json.loads(resp.read().decode("utf-8"))
                token_ok = bool(h_data.get("ok"))
        except urllib.error.HTTPError as exc:
            token_err = f"HTTP {exc.code} (Sai X-Sync-Token so với config.php trên Tenten)"
        except Exception as exc:
            token_err = str(exc)
    else:
        token_err = "Chưa nhập X-Sync-Token."

    return {
        "relay_reachable": bool(health_data.get("ok")),
        "token_ok": token_ok,
        "token_error": token_err,
        "php_version": health_data.get("php_version", ""),
        "cached_files_count": health_data.get("cached_files_count", 0),
        "latest_export": health_data.get("latest_export"),
        "dvcqg_test": health_data.get("dvcqg_test"),
    }


def run_sync_pipeline(
    *,
    trigger_type: str = "manual",
    triggered_by: str = "system",
    dry_run: bool = False,
    force_rebuild: bool = False,
    rebuild_vector: bool | None = None,
    reload_neo4j: bool | None = None,
    request_delay: float = 0.2,
) -> dict[str, Any]:
    """
    Thực thi toàn bộ chu trình kéo dữ liệu từ Cổng DVCQG (trực tiếp hoặc qua Trạm Tenten VN)
    -> Chuẩn hóa -> So sánh thay đổi -> Cập nhật Vector Index tăng dần -> Nạp lại Neo4j -> Ghi lịch sử SQLite.
    """
    init_db()
    if not _SYNC_LOCK.acquire(blocking=False):
        raise RuntimeError("Hệ thống đang chạy một tiến trình đồng bộ khác. Vui lòng đợi hoàn tất.")

    t0 = time.perf_counter()
    started_iso = datetime.now(timezone.utc).isoformat()
    settings = get_sync_settings(include_secret=True)
    do_vector = settings["auto_rebuild_vector"] if rebuild_vector is None else rebuild_vector
    do_neo4j = settings["auto_reload_neo4j"] if reload_neo4j is None else reload_neo4j
    relay_url = (settings.get("relay_url") or "").strip()
    relay_token = (settings.get("relay_token") or "").strip()
    relay_mode = (settings.get("relay_mode") or "relay").strip()
    use_relay = bool(relay_url and relay_token)

    run_id = create_sync_run(
        trigger_type=trigger_type,
        triggered_by=triggered_by,
        dry_run=dry_run,
        force_rebuild=force_rebuild,
        started_at=started_iso,
    )

    source_label = "Trạm Tenten VN" if use_relay else "Cổng DVCQG trực tiếp"
    _set_progress(
        running=True,
        run_id=run_id,
        stage="starting",
        current=0,
        total=0,
        message=f"Đang khởi tạo phiên đồng bộ qua {source_label}...",
        started_at=started_iso,
    )

    try:
        if not CATALOG_PATH.exists():
            raise FileNotFoundError(f"Không tìm thấy danh mục thủ tục tại {CATALOG_PATH}")

        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        catalog_procs = catalog.get("procedures", [])
        total_procs = len(catalog_procs)

        old_procs: list[dict] = []
        if PROCEDURES_JSON_PATH.exists():
            old_procs = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))

        DETAILS_DIR.mkdir(parents=True, exist_ok=True)
        links_by_code = _build_links_by_code()

        fetched_ok = 0
        failed_details: list[dict[str, str]] = []
        fresh_raw_records: dict[str, dict] = {}

        # Bước 1A: Chế độ lấy gói Export từ Service Tenten (1 request duy nhất)
        if use_relay and relay_mode == "export":
            _set_progress(
                stage="fetching",
                current=0,
                total=total_procs,
                message="Đang tải gói dữ liệu đồng bộ (export) từ Trạm Hosting Tenten VN...",
            )
            bundle = _fetch_export_bundle_from_relay(relay_url, relay_token)
            records = bundle.get("records") or []
            if not records:
                raise RuntimeError(
                    "Trạm Tenten chưa có dữ liệu trong gói export. Hãy bấm 'Kéo & Đồng bộ' trên trang Tenten hoặc chuyển sang chế độ 'Relay trực tiếp'."
                )
            for idx_r, rec in enumerate(records, start=1):
                code = (rec.get("catalog_meta") or {}).get("ma_thu_tuc")
                if not code or not isinstance(rec.get("api_data"), dict):
                    continue
                fresh_raw_records[code] = rec
                fetched_ok += 1
                if not dry_run:
                    (DETAILS_DIR / f"{code}.json").write_text(
                        json.dumps(rec, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                _set_progress(
                    stage="fetching",
                    current=min(idx_r, total_procs),
                    total=total_procs,
                    message=f"Đã nhận {idx_r}/{len(records)} thủ tục từ Trạm Tenten VN...",
                )
        else:
            # Bước 1B: Kéo từng thủ tục (qua Tenten Relay hoặc gọi trực tiếp dichvucong.gov.vn)
            consecutive_failures = 0
            for idx, proc in enumerate(catalog_procs, start=1):
                code = proc["ma_thu_tuc"]
                url = proc["url"]
                _set_progress(
                    stage="fetching",
                    current=idx,
                    total=total_procs,
                    message=f"Đang kéo ({source_label}) {idx}/{total_procs}: {code} — {proc['ten_thu_tuc'][:44]}...",
                )

                detail_file = DETAILS_DIR / f"{code}.json"
                existing_raw = None
                if detail_file.exists():
                    try:
                        existing_raw = json.loads(detail_file.read_text(encoding="utf-8"))
                    except Exception:
                        existing_raw = None

                if "/thu-tuc-hanh-chinh/" not in url:
                    if existing_raw:
                        fresh_raw_records[code] = existing_raw
                    continue

                uuid_part = url.rstrip("/").split("/")[-1]
                try:
                    if use_relay:
                        result = _fetch_via_relay(relay_url, relay_token, uuid_part, url, timeout=20)
                    else:
                        result = fetch_procedure_detail(uuid_part, referer=url)

                    if result.get("code") == "OK" and isinstance(result.get("data"), dict):
                        record = {"catalog_meta": proc, "api_data": result["data"]}
                        fresh_raw_records[code] = record
                        fetched_ok += 1
                        consecutive_failures = 0
                        if not dry_run:
                            detail_file.write_text(
                                json.dumps(record, ensure_ascii=False, indent=2),
                                encoding="utf-8",
                            )
                    else:
                        err_msg = f"Phản hồi API không hợp lệ ({str(result)[:100]})"
                        failed_details.append({"ma_thu_tuc": code, "error": err_msg})
                        consecutive_failures += 1
                        if existing_raw:
                            fresh_raw_records[code] = existing_raw
                except (urllib.error.URLError, TimeoutError, Exception) as exc:
                    failed_details.append({"ma_thu_tuc": code, "error": str(exc)[:180]})
                    consecutive_failures += 1
                    if existing_raw:
                        fresh_raw_records[code] = existing_raw

                # Ngắt nhanh sau 3 thủ tục đầu liên tiếp lỗi (tránh treo chờ 24 phút khi bị Geo-blocking)
                if fetched_ok == 0 and consecutive_failures >= 3:
                    hint = (
                        "Hãy kiểm tra lại URL & X-Sync-Token của Trạm Tenten."
                        if use_relay
                        else "Cổng DVCQG đang chặn IP nước ngoài (AWS Singapore). Hãy điền URL & Token Trạm Hosting Tenten VN trong cấu hình!"
                    )
                    raise RuntimeError(
                        f"Ngắt nhanh sau 3 thủ tục đầu tiên bị lỗi kết nối ({failed_details[0]['error']}). {hint}"
                    )

                if request_delay > 0:
                    time.sleep(request_delay)

        # Nếu có file details cũ khác ngoài catalog vẫn giữ nguyên để không mất dữ liệu
        for f in sorted(DETAILS_DIR.glob("*.json")):
            if f.stem not in fresh_raw_records:
                try:
                    fresh_raw_records[f.stem] = json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    pass

        # Nếu không tải được bất kỳ thủ tục nào -> báo lỗi kết nối Cổng DVCQG
        if fetched_ok == 0 and failed_details:
            raise RuntimeError(
                f"Không thể kết nối Cổng DVCQG (0/{total_procs} thủ tục thành công). "
                f"Lỗi đầu tiên: {failed_details[0]['error']}"
            )

        # Bước 2: Chuẩn hóa dữ liệu mới & so sánh thay đổi từng thủ tục
        _set_progress(
            stage="diffing",
            current=total_procs,
            total=total_procs,
            message="Đang chuẩn hóa dữ liệu và đối chiếu thay đổi pháp lý...",
        )
        new_procs = [normalize_one(rec, links_by_code) for rec in fresh_raw_records.values()]
        domain_order = {"Hộ tịch": 1, "Cư trú": 2, "Liên thông Hộ tịch - Cư trú": 3}
        new_procs.sort(key=lambda x: (domain_order.get(x["linh_vuc"], 9), x["ma_thu_tuc"]))

        changed_details = _diff_procedures(old_procs, new_procs)
        changed_count = len(changed_details)

        reembedded_chunks = 0
        neo4j_reloaded = False

        if dry_run:
            status = "dry_run"
            if changed_count > 0:
                summary = (
                    f"[Kiểm tra thử] Phát hiện {changed_count}/{total_procs} thủ tục có thay đổi trên Cổng DVCQG "
                    f"(chưa ghi đè dữ liệu)."
                )
            else:
                summary = (
                    f"[Kiểm tra thử] Đã kiểm tra {fetched_ok}/{total_procs} thủ tục — "
                    f"dữ liệu hiện tại đã khớp mới nhất với Cổng DVCQG."
                )
        else:
            should_apply = (changed_count > 0) or force_rebuild
            if should_apply:
                _set_progress(
                    stage="saving",
                    message=f"Đang lưu {len(new_procs)} thủ tục chuẩn hóa (có {changed_count} thủ tục thay đổi)...",
                )
                _write_processed_outputs(new_procs)

                if do_vector:
                    _, reembedded_chunks = _incremental_rebuild_vector_index(
                        new_procs, force_all=force_rebuild
                    )

                if do_neo4j:
                    _set_progress(
                        stage="neo4j",
                        message="Đang đồng bộ lại Đồ thị tri thức Neo4j...",
                    )
                    load_graph(reset=True)
                    neo4j_reloaded = True

                status = "partial" if failed_details else "updated"
                summary = (
                    f"Đã cập nhật {changed_count} thủ tục thay đổi "
                    f"(tải {fetched_ok}/{total_procs}, embed mới {reembedded_chunks} đoạn"
                    f"{', đã nạp lại Neo4j' if neo4j_reloaded else ''})."
                )
            else:
                status = "partial" if failed_details else "no_change"
                summary = (
                    f"Đã kiểm tra {fetched_ok}/{total_procs} thủ tục từ Cổng DVCQG — "
                    f"không phát hiện thay đổi mới."
                )

        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        finished_iso = datetime.now(timezone.utc).isoformat()

        result_record = finish_sync_run(
            run_id=run_id,
            status=status,
            finished_at=finished_iso,
            duration_ms=duration_ms,
            total_checked=total_procs,
            fetched_ok=fetched_ok,
            failed_count=len(failed_details),
            changed_count=changed_count,
            reembedded_chunks=reembedded_chunks,
            neo4j_reloaded=neo4j_reloaded,
            changed_details=changed_details,
            failed_details=failed_details,
            summary=summary,
            error_message="",
        )
        if not dry_run:
            mark_sync_schedule_ran(finished_iso)

        _set_progress(
            running=False,
            stage="done",
            current=total_procs,
            total=total_procs,
            message=summary,
        )
        return result_record

    except Exception as exc:
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        finished_iso = datetime.now(timezone.utc).isoformat()
        err_text = str(exc)
        finish_sync_run(
            run_id=run_id,
            status="failed",
            finished_at=finished_iso,
            duration_ms=duration_ms,
            total_checked=0,
            fetched_ok=0,
            failed_count=0,
            changed_count=0,
            reembedded_chunks=0,
            neo4j_reloaded=False,
            changed_details=[],
            failed_details=[],
            summary=f"Đồng bộ thất bại: {err_text[:180]}",
            error_message=err_text,
        )
        _set_progress(
            running=False,
            stage="error",
            message=f"Lỗi đồng bộ: {err_text[:180]}",
        )
        raise
    finally:
        _SYNC_LOCK.release()


def start_sync_in_background(**kwargs: Any) -> dict[str, Any]:
    """
    Khởi chạy đồng bộ thông minh:
      - Nếu Collector Agent tại Việt Nam đang Online -> giao việc cho Collector VN (~15s, không bị Geo-blocking).
      - Ngược lại -> chạy trực tiếp ở luồng nền trên server (hoặc qua Relay nếu có cấu hình).
    """
    if is_sync_running():
        raise RuntimeError("Hệ thống đang chạy một phiên đồng bộ khác. Vui lòng đợi hoàn tất.")

    settings = get_sync_settings()
    if settings.get("collector_online"):
        return enqueue_collector_job(
            trigger_type=str(kwargs.get("trigger_type", "manual")),
            triggered_by=str(kwargs.get("triggered_by", "system")),
            dry_run=bool(kwargs.get("dry_run", False)),
            force_rebuild=bool(kwargs.get("force_rebuild", False)),
        )

    def _worker() -> None:
        try:
            run_sync_pipeline(**kwargs)
        except Exception as exc:
            print(f"[sync_dvcqg] Background sync error: {exc}", flush=True)

    t = threading.Thread(target=_worker, name="dvcqg-sync-worker", daemon=True)
    t.start()
    # Chờ ngắn 150ms để _SYNC_PROGRESS nhận run_id mới
    time.sleep(0.15)
    return get_live_sync_progress()


def update_procedure_manually(
    *,
    ma_thu_tuc: str,
    updates: dict[str, Any],
    edited_by: str,
    note: str = "",
) -> dict[str, Any]:
    """
    Chỉnh sửa trực tiếp 1 thủ tục bằng tay từ trang Quản trị (Admin):
      1. Cập nhật data/processed/procedures.json (+ legal_documents.json & dataset_stats.json)
      2. Cập nhật Vector Index tăng dần (chỉ re-embed đúng các đoạn thay đổi của thủ tục này)
      3. Nạp lại Đồ thị tri thức Neo4j và xóa cache RAM
      4. Ghi log đầy đủ vào bảng sync_history (trigger_type = 'manual_edit')
    """
    import uuid as _uuid

    init_db()
    if not _SYNC_LOCK.acquire(blocking=False):
        raise RuntimeError("Hệ thống đang chạy một phiên đồng bộ khác. Vui lòng đợi hoàn tất rồi thử lại.")

    t0 = time.perf_counter()
    started_iso = datetime.now(timezone.utc).isoformat()
    run_id = create_sync_run(
        trigger_type="manual_edit",
        triggered_by=edited_by,
        dry_run=False,
        force_rebuild=False,
        started_at=started_iso,
    )

    try:
        if not PROCEDURES_JSON_PATH.exists():
            raise FileNotFoundError(f"Không tìm thấy {PROCEDURES_JSON_PATH}")

        procedures: list[dict] = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))
        target_idx = next(
            (i for i, p in enumerate(procedures) if p.get("ma_thu_tuc") == ma_thu_tuc),
            None,
        )
        if target_idx is None:
            raise KeyError(f"Không tìm thấy thủ tục mã {ma_thu_tuc}.")

        old_proc = json.loads(json.dumps(procedures[target_idx], ensure_ascii=False))
        new_proc = json.loads(json.dumps(old_proc, ensure_ascii=False))

        # Các trường văn bản cơ bản
        for key in ("ten_thu_tuc", "linh_vuc", "thoi_han_giai_quyet", "le_phi"):
            if key in updates and updates[key] is not None:
                new_proc[key] = str(updates[key]).strip()

        if "hinh_thuc_nop" in updates and isinstance(updates["hinh_thuc_nop"], list):
            new_proc["hinh_thuc_nop"] = [str(x).strip() for x in updates["hinh_thuc_nop"] if str(x).strip()]

        if "co_quan_thuc_hien" in updates and isinstance(updates["co_quan_thuc_hien"], list):
            agencies = []
            for a in updates["co_quan_thuc_hien"]:
                name = str(a.get("ten", "") if isinstance(a, dict) else a).strip()
                if not name:
                    continue
                cap = (
                    str(a.get("cap_thuc_hien", "")).strip()
                    if isinstance(a, dict) and a.get("cap_thuc_hien")
                    else ("Cấp tỉnh" if "tỉnh" in name.lower() or "sở" in name.lower() else "Cấp xã")
                )
                agencies.append({"ten": name, "cap_thuc_hien": cap})
            if agencies:
                new_proc["co_quan_thuc_hien"] = agencies

        if "ket_qua_giai_quyet" in updates and isinstance(updates["ket_qua_giai_quyet"], list):
            results = []
            for idx_r, r in enumerate(updates["ket_qua_giai_quyet"], start=1):
                name = str(r.get("ten", "") if isinstance(r, dict) else r).strip()
                if not name:
                    continue
                ma_kq = (
                    str(r.get("ma_ket_qua", "")).strip()
                    if isinstance(r, dict) and r.get("ma_ket_qua")
                    else f"KQ.{ma_thu_tuc}.{idx_r}"
                )
                results.append({"ma_ket_qua": ma_kq, "ten": name})
            new_proc["ket_qua_giai_quyet"] = results

        if "thanh_phan_ho_so" in updates and isinstance(updates["thanh_phan_ho_so"], list):
            cleaned_docs = []
            used_ids: set[str] = set()
            for idx_d, d in enumerate(updates["thanh_phan_ho_so"], start=1):
                if not isinstance(d, dict):
                    continue
                ten = str(d.get("ten", "")).strip()
                if not ten:
                    continue
                doc_id = str(d.get("id", "")).strip()
                if not doc_id or doc_id in used_ids:
                    doc_id = f"manual_{ma_thu_tuc}_{_uuid.uuid4().hex[:10]}"
                used_ids.add(doc_id)
                loai = "xuat_trinh" if str(d.get("loai", "")).strip() == "xuat_trinh" else "nop"
                cleaned_docs.append(
                    {
                        "id": doc_id,
                        "ma_giay_to": str(d.get("ma_giay_to", "")).strip(),
                        "ten": ten,
                        "loai": loai,
                        "bat_buoc": bool(d.get("bat_buoc", True)),
                        "ban_chinh": max(0, int(d.get("ban_chinh") or 0)),
                        "ban_sao": max(0, int(d.get("ban_sao") or 0)),
                        "co_bieu_mau_dien_tu": bool(d.get("co_bieu_mau_dien_tu", False)),
                        "truong_hop_ap_dung": str(d.get("truong_hop_ap_dung") or "Hồ sơ chung").strip(),
                        "la_ket_qua_cua_thu_tuc": d.get("la_ket_qua_cua_thu_tuc") or None,
                    }
                )
            new_proc["thanh_phan_ho_so"] = cleaned_docs

        if "trinh_tu_thuc_hien" in updates and isinstance(updates["trinh_tu_thuc_hien"], list):
            cleaned_steps = []
            for idx_s, st in enumerate(updates["trinh_tu_thuc_hien"], start=1):
                if not isinstance(st, dict):
                    continue
                mo_ta = str(st.get("mo_ta", "")).strip()
                ten_buoc = str(st.get("ten_buoc") or f"Bước {idx_s}").strip()
                if not mo_ta and not ten_buoc:
                    continue
                cleaned_steps.append(
                    {
                        "so_thu_tu": idx_s,
                        "nhom_truong_hop": str(st.get("nhom_truong_hop") or "Chung").strip(),
                        "ten_buoc": ten_buoc,
                        "mo_ta": mo_ta,
                    }
                )
            new_proc["trinh_tu_thuc_hien"] = cleaned_steps

        if "dieu_kien" in updates and isinstance(updates["dieu_kien"], list):
            cleaned_conds = []
            for c in updates["dieu_kien"]:
                if not isinstance(c, dict):
                    continue
                mo_ta = str(c.get("mo_ta", "")).strip()
                if not mo_ta:
                    continue
                cleaned_conds.append(
                    {
                        "nhom_truong_hop": str(c.get("nhom_truong_hop") or "Điều kiện chung").strip(),
                        "mo_ta": mo_ta,
                    }
                )
            new_proc["dieu_kien"] = cleaned_conds

        if "can_cu_phap_ly" in updates and isinstance(updates["can_cu_phap_ly"], list):
            cleaned_laws = []
            seen_codes: set[str] = set()
            for lb in updates["can_cu_phap_ly"]:
                if not isinstance(lb, dict):
                    continue
                so_hieu = str(lb.get("so_hieu", "")).strip()
                ten = str(lb.get("ten", "")).strip()
                if not so_hieu or so_hieu in seen_codes:
                    continue
                seen_codes.add(so_hieu)
                cleaned_laws.append(
                    {
                        "id": str(lb.get("id") or f"law_{_uuid.uuid4().hex[:10]}").strip(),
                        "so_hieu": so_hieu,
                        "ten": ten or so_hieu,
                    }
                )
            new_proc["can_cu_phap_ly"] = cleaned_laws

        changed_details = _diff_procedures([old_proc], [new_proc])
        reembedded_chunks = 0
        neo4j_reloaded = False

        if changed_details:
            procedures[target_idx] = new_proc
            _write_processed_outputs(procedures)
            _, reembedded_chunks = _incremental_rebuild_vector_index(procedures, force_all=False)
            load_graph(reset=True)
            neo4j_reloaded = True
            fields_txt = ", ".join(changed_details[0]["changed_fields"])
            note_suffix = f" | Ghi chú: {note.strip()}" if note.strip() else ""
            summary = (
                f"[Chỉnh sửa thủ công] Mã {ma_thu_tuc} ({fields_txt}) — "
                f"embed mới {reembedded_chunks} đoạn, đã nạp lại Neo4j.{note_suffix}"
            )
            status = "updated"
        else:
            summary = f"[Chỉnh sửa thủ công] Mã {ma_thu_tuc} — không có trường nào thay đổi."
            status = "no_change"

        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        finished_iso = datetime.now(timezone.utc).isoformat()
        record = finish_sync_run(
            run_id=run_id,
            status=status,
            finished_at=finished_iso,
            duration_ms=duration_ms,
            total_checked=1,
            fetched_ok=1,
            failed_count=0,
            changed_count=len(changed_details),
            reembedded_chunks=reembedded_chunks,
            neo4j_reloaded=neo4j_reloaded,
            changed_details=changed_details,
            failed_details=[],
            summary=summary,
            error_message="",
        )
        return {
            "status": status,
            "procedure": new_proc,
            "sync_record": record,
        }
    except Exception as exc:
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        finished_iso = datetime.now(timezone.utc).isoformat()
        finish_sync_run(
            run_id=run_id,
            status="failed",
            finished_at=finished_iso,
            duration_ms=duration_ms,
            total_checked=1,
            fetched_ok=0,
            failed_count=1,
            changed_count=0,
            reembedded_chunks=0,
            neo4j_reloaded=False,
            changed_details=[],
            failed_details=[{"ma_thu_tuc": ma_thu_tuc, "error": str(exc)[:180]}],
            summary=f"[Chỉnh sửa thủ công] Lỗi khi cập nhật mã {ma_thu_tuc}: {str(exc)[:150]}",
            error_message=str(exc),
        )
        raise
    finally:
        _SYNC_LOCK.release()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tự động kéo & đồng bộ dữ liệu thủ tục mới nhất từ Cổng DVCQG (dichvucong.gov.vn)."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chỉ kiểm tra & so sánh thay đổi từ Cổng DVCQG, không ghi đè dữ liệu.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ép nạp lại toàn bộ Vector Index và Neo4j kể cả khi không phát hiện thay đổi.",
    )
    parser.add_argument("--skip-vector", action="store_true", help="Bỏ qua bước cập nhật Vector Index.")
    parser.add_argument("--skip-neo4j", action="store_true", help="Bỏ qua bước nạp lại Neo4j.")
    parser.add_argument(
        "--trigger",
        default="cli",
        choices=["cli", "manual", "scheduled"],
        help="Nguồn kích hoạt ghi vào lịch sử đồng bộ.",
    )
    parser.add_argument("--by", default="cli-admin", help="Tên/email người kích hoạt.")
    args = parser.parse_args()

    print("=== BẮT ĐẦU ĐỒNG BỘ DỮ LIỆU CỔNG DỊCH VỤ CÔNG QUỐC GIA ===")
    res = run_sync_pipeline(
        trigger_type=args.trigger,
        triggered_by=args.by,
        dry_run=args.dry_run,
        force_rebuild=args.force,
        rebuild_vector=(False if args.skip_vector else None),
        reload_neo4j=(False if args.skip_neo4j else None),
    )
    print(f"Mã phiên    : {res['id']}")
    print(f"Trạng thái  : {res['status']}")
    print(f"Kết quả     : {res['summary']}")
    print(f"Thời lượng  : {res['duration_ms'] / 1000:.1f}s")
    if res.get("changed_details"):
        print("Các thủ tục thay đổi:")
        for ch in res["changed_details"]:
            print(f"  - {ch['ma_thu_tuc']} ({ch['ten_thu_tuc']}): {', '.join(ch['changed_fields'])}")


if __name__ == "__main__":
    main()
