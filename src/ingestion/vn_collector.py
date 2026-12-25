"""
VN Collector Agent — Trạm kéo dữ liệu Cổng DVCQG (dichvucong.gov.vn) chạy trên máy Windows tại Việt Nam
và đồng bộ trực tiếp với máy chủ Chatbot AWS EC2 (https://chatbot.quinmon.id.vn).

Cách chạy nhanh:
  1. Nháy đúp file deploy\\start_vn_collector.bat (lần đầu dán Mã kết nối lấy từ trang Admin).
  2. Hoặc chạy bằng PowerShell:
     .\\.venv\\Scripts\\python.exe -m src.ingestion.vn_collector --server https://chatbot.quinmon.id.vn --token <MA_KET_NOI>

Cơ chế:
  - Gửi nhịp tim (poll) mỗi 6 giây tới AWS EC2 -> Trang Admin hiện xanh "Đang kết nối (Online)".
  - Khi đến giờ Lịch tự động trên EC2 hoặc Admin bấm "Kéo & Cập nhật ngay" / "Dry-run":
      Collector kéo 49 thủ tục từ dichvucong.gov.vn bằng IP Việt Nam (~15s),
      chuẩn hóa, nén Gzip (~175 KB) và gửi lên EC2 để EC2 cập nhật Vector Index + Neo4j & ghi lịch sử.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.ingestion.fetch_dvcqg import CATALOG_PATH, DETAILS_DIR, fetch_procedure_detail
from src.ingestion.normalize import CROSS_PROCEDURE_LINKS, normalize_one

TOKEN_CACHE_PATH = ROOT_DIR / ".collector_token"
DEFAULT_SERVER = "https://chatbot.quinmon.id.vn"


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


def _http_json(
    url: str,
    *,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json",
            "X-Collector-Token": token,
            "User-Agent": "Chatbot-TTHC-VN-Collector/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _load_or_prompt_token(cli_token: str) -> str:
    tok = (cli_token or "").strip()
    if tok:
        TOKEN_CACHE_PATH.write_text(tok, encoding="utf-8")
        return tok
    if TOKEN_CACHE_PATH.exists():
        saved = TOKEN_CACHE_PATH.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    print("=" * 68)
    print("  VN COLLECTOR AGENT — KẾT NỐI CỔNG DVCQG VỚI CHATBOT AWS EC2")
    print("=" * 68)
    print("Lần đầu chạy: Hãy mở https://chatbot.quinmon.id.vn/admin.php ->")
    print("mục 'Collector Agent Việt Nam' -> bấm 'Sao chép Mã kết nối' rồi dán vào đây.")
    tok = input("\nNhập Mã kết nối (Collector Token): ").strip()
    if not tok:
        raise SystemExit("Chưa nhập Mã kết nối. Đã dừng.")
    TOKEN_CACHE_PATH.write_text(tok, encoding="utf-8")
    print(f"[OK] Đã lưu Mã kết nối cục bộ tại {TOKEN_CACHE_PATH.name} cho các lần mở sau.\n")
    return tok


def fetch_and_normalize_all(
    *,
    server: str,
    token: str,
    run_id: str | None,
    request_delay: float = 0.15,
) -> tuple[list[dict], int, int, list[dict[str, str]], float]:
    t0 = time.perf_counter()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    catalog_procs = catalog.get("procedures", [])
    total = len(catalog_procs)

    DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    links_by_code = _build_links_by_code()

    fetched_ok = 0
    failed_details: list[dict[str, str]] = []
    raw_records: dict[str, dict] = {}

    progress_checkpoints = {15, 30, 45}

    for idx, proc in enumerate(catalog_procs, start=1):
        code = proc["ma_thu_tuc"]
        url = proc["url"]
        detail_file = DETAILS_DIR / f"{code}.json"

        existing_raw = None
        if detail_file.exists():
            try:
                existing_raw = json.loads(detail_file.read_text(encoding="utf-8"))
            except Exception:
                existing_raw = None

        if "/thu-tuc-hanh-chinh/" not in url:
            if existing_raw:
                raw_records[code] = existing_raw
            continue

        uuid_part = url.rstrip("/").split("/")[-1]
        try:
            result = fetch_procedure_detail(uuid_part, referer=url)
            if result.get("code") == "OK" and isinstance(result.get("data"), dict):
                rec = {"catalog_meta": proc, "api_data": result["data"]}
                raw_records[code] = rec
                fetched_ok += 1
                detail_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"  [OK {fetched_ok:02d}/{total}] {code} — {proc['ten_thu_tuc'][:52]}", flush=True)
            else:
                err_msg = f"Phản hồi API không hợp lệ ({str(result)[:80]})"
                failed_details.append({"ma_thu_tuc": code, "error": err_msg})
                if existing_raw:
                    raw_records[code] = existing_raw
                print(f"  [WARN] {code}: {err_msg}", flush=True)
        except Exception as exc:
            failed_details.append({"ma_thu_tuc": code, "error": str(exc)[:180]})
            if existing_raw:
                raw_records[code] = existing_raw
            print(f"  [ERR] {code}: {exc}", flush=True)

        # Chỉ gửi tối đa 3 mốc tiến độ (15, 30, 45) để vừa mượt thanh tiến trình vừa không chạm rate-limit POST của Nginx
        if run_id and idx in progress_checkpoints:
            try:
                _http_json(
                    f"{server}/api_proxy.php?action=collector_progress",
                    token=token,
                    method="POST",
                    payload={
                        "run_id": run_id,
                        "current": idx,
                        "total": total,
                        "stage": "fetching",
                        "message": f"Collector Việt Nam đang kéo thủ tục {idx}/{total} từ dichvucong.gov.vn...",
                    },
                    timeout=15,
                )
            except Exception:
                pass

        if request_delay > 0:
            time.sleep(request_delay)

    # Bổ sung các file details cũ nếu nằm ngoài catalog
    for f in sorted(DETAILS_DIR.glob("*.json")):
        if f.stem not in raw_records:
            try:
                raw_records[f.stem] = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                pass

    if fetched_ok == 0 and failed_details:
        raise RuntimeError(f"Không tải được thủ tục nào từ dichvucong.gov.vn ({failed_details[0]['error']})")

    new_procs = [normalize_one(rec, links_by_code) for rec in raw_records.values()]
    duration_ms = round((time.perf_counter() - t0) * 1000, 1)
    return new_procs, total, fetched_ok, failed_details, duration_ms


def run_one_job(
    *,
    server: str,
    token: str,
    job: dict[str, Any] | None,
    dry_run: bool = False,
    force_rebuild: bool = False,
) -> None:
    run_id = job.get("run_id") if job else None
    is_dry = bool(job.get("dry_run")) if job else dry_run
    is_force = bool(job.get("force_rebuild")) if job else force_rebuild
    trig_type = (job.get("trigger_type") if job else "cli") or "cli"
    trig_by = (job.get("triggered_by") if job else f"vn-collector@{socket.gethostname()}")

    print(
        f"\n[SYNC] Bắt đầu kéo dữ liệu từ Cổng DVCQG (run_id={run_id or 'trực tiếp'}, dry_run={is_dry})...",
        flush=True,
    )
    try:
        new_procs, total, fetched_ok, failed_details, duration_ms = fetch_and_normalize_all(
            server=server,
            token=token,
            run_id=run_id,
        )
        raw_bytes = json.dumps(new_procs, ensure_ascii=False).encode("utf-8")
        gz_b64 = base64.b64encode(gzip.compress(raw_bytes, compresslevel=9)).decode("ascii")
        print(
            f"[UPLOAD] Đã kéo xong {fetched_ok}/{total} thủ tục ({duration_ms/1000:.1f}s). "
            f"Đang gửi gói nén ({len(gz_b64)//1024} KB) lên {server}...",
            flush=True,
        )
        res = _http_json(
            f"{server}/api_proxy.php?action=collector_submit",
            token=token,
            method="POST",
            payload={
                "run_id": run_id,
                "procedures_gz_b64": gz_b64,
                "total_checked": total,
                "fetched_ok": fetched_ok,
                "failed_details": failed_details,
                "duration_ms": duration_ms,
                "dry_run": is_dry,
                "force_rebuild": is_force,
                "trigger_type": trig_type,
                "triggered_by": trig_by,
            },
            timeout=120,
        )
        rec = res.get("record") or {}
        print(f"[THÀNH CÔNG] Trạng thái: {rec.get('status')} — {rec.get('summary')}\n", flush=True)
    except Exception as exc:
        print(f"[LỖI] {exc}\n", flush=True)
        if run_id:
            try:
                _http_json(
                    f"{server}/api_proxy.php?action=collector_fail",
                    token=token,
                    method="POST",
                    payload={"run_id": run_id, "error_message": str(exc)[:400]},
                    timeout=15,
                )
            except Exception:
                pass


def main() -> None:
    parser = argparse.ArgumentParser(
        description="VN Collector Agent kéo dữ liệu Cổng DVCQG từ IP Việt Nam đẩy lên AWS EC2."
    )
    parser.add_argument("--server", default=DEFAULT_SERVER, help="URL máy chủ Chatbot AWS EC2")
    parser.add_argument("--token", default="", help="Mã kết nối Collector Token lấy từ trang Admin")
    parser.add_argument("--interval", type=int, default=6, help="Chu kỳ gửi nhịp tim (giây, mặc định 6s)")
    parser.add_argument("--once", action="store_true", help="Chạy kéo & đẩy lên EC2 ngay 1 lần rồi thoát")
    parser.add_argument("--dry-run", action="store_true", help="Dùng kèm --once để chỉ kiểm tra thay đổi")
    parser.add_argument("--force", action="store_true", help="Dùng kèm --once để ép nạp lại toàn bộ")
    args = parser.parse_args()

    server = args.server.rstrip("/")
    token = _load_or_prompt_token(args.token)
    host = socket.gethostname()

    if args.once:
        run_one_job(server=server, token=token, job=None, dry_run=args.dry_run, force_rebuild=args.force)
        return

    print(f"[VN COLLECTOR] Đang kết nối tới {server} (Máy: {host})...")
    print("[VN COLLECTOR] Giữ cửa sổ này mở để trang Admin hiện 'Đang kết nối (Online)' và tự động chạy đúng lịch!\n")

    connected_once = False
    while True:
        try:
            q_host = urllib.parse.quote(host)
            resp = _http_json(
                f"{server}/api_proxy.php?action=collector_poll&host={q_host}",
                token=token,
                method="GET",
                timeout=15,
            )
            if not connected_once:
                print(f"[ONLINE] Kết nối thành công với {server}! Đang chờ lệnh từ trang Admin / Lịch tự động...", flush=True)
                connected_once = True

            job = resp.get("job")
            if job:
                run_one_job(server=server, token=token, job=job)
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                print("[LỖI 401] Mã kết nối (Collector Token) không đúng! Hãy xóa file .collector_token và nhập lại từ trang Admin.", flush=True)
                if TOKEN_CACHE_PATH.exists():
                    TOKEN_CACHE_PATH.unlink(missing_ok=True)
                sys.exit(1)
            print(f"[CẢNH BÁO] HTTP {exc.code} khi kết nối {server}, thử lại sau {args.interval}s...", flush=True)
        except KeyboardInterrupt:
            print("\n[ĐÃ DỪNG] Collector Agent đã tắt gọn gàng.")
            break
        except Exception as exc:
            print(f"[MẤT KẾT NỐI TẠM THỜI] {exc} — thử lại sau {args.interval}s...", flush=True)

        time.sleep(max(4, args.interval))


if __name__ == "__main__":
    main()
