"""
Script tải dữ liệu chi tiết 49 thủ tục hành chính công (Hộ tịch, Cư trú & Liên thông)
từ API công khai của Cổng Dịch vụ công Quốc gia (dichvucong.gov.vn).
Lưu dữ liệu thô vào data/raw/details/<ma_thu_tuc>.json để phục vụ chuẩn hóa & nạp Neo4j/Vector DB.
"""

import json
import time
import urllib.request
import urllib.error
from pathlib import Path

API_URL = "https://dichvucong.gov.vn/api/v1/configuring/formality/get-formality-by-citizen"
ROOT_DIR = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT_DIR / "data" / "raw" / "procedure_catalog.json"
DETAILS_DIR = ROOT_DIR / "data" / "raw" / "details"


def fetch_procedure_detail(uuid: str, referer: str) -> dict:
    payload = json.dumps({"id": uuid}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json",
            "Origin": "https://dichvucong.gov.vn",
            "Referer": referer,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
            ),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    procedures = catalog["procedures"]

    success, skipped, failed = 0, 0, []
    sample_keys = None

    for proc in procedures:
        url = proc["url"]
        code = proc["ma_thu_tuc"]
        if "/thu-tuc-hanh-chinh/" not in url:
            skipped += 1
            print(f"[SKIP] {code} (URL liên thông cũ dạng khác): {url}")
            continue

        uuid = url.rstrip("/").split("/")[-1]
        out_file = DETAILS_DIR / f"{code}.json"

        try:
            result = fetch_procedure_detail(uuid, referer=url)
            if result.get("code") == "OK" and isinstance(result.get("data"), dict):
                record = {
                    "catalog_meta": proc,
                    "api_data": result["data"],
                }
                out_file.write_text(
                    json.dumps(record, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                if sample_keys is None:
                    sample_keys = sorted(result["data"].keys())
                success += 1
                print(f"[OK {success:02d}] {code} - {proc['ten_thu_tuc'][:60]}")
            else:
                failed.append((code, f"Unexpected response: {str(result)[:120]}"))
                print(f"[FAIL] {code}: unexpected response")
        except (urllib.error.URLError, TimeoutError, Exception) as exc:
            failed.append((code, str(exc)))
            print(f"[ERR] {code}: {exc}")

        time.sleep(0.25)

    print("\n=== TỔNG KẾT TẢI DỮ LIỆU ===")
    print(f"Thành công : {success}")
    print(f"Bỏ qua     : {skipped}")
    print(f"Lỗi        : {len(failed)}")
    if failed:
        for code, err in failed:
            print(f"  - {code}: {err}")
    if sample_keys:
        print(f"Các trường dữ liệu API: {sample_keys}")


if __name__ == "__main__":
    main()
