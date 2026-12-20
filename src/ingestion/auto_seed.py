"""
Tự động kiểm tra và nạp Đồ thị tri thức Neo4j khi khởi chạy container API (PI 4.2).
Giúp đóng gói Docker chạy trên bất kỳ máy mới nào: nếu Neo4j còn trống sẽ tự động
nạp toàn bộ 49 thủ tục (1.265 nút, 2.429 quan hệ) trước khi bật FastAPI.
"""

import sys
import time
from pathlib import Path
from neo4j import GraphDatabase

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from src.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE
from src.ingestion.load_neo4j import load_graph


def wait_and_seed(max_wait_sec: int = 90) -> None:
    deadline = time.time() + max_wait_sec
    driver = None

    while time.time() < deadline:
        try:
            driver = GraphDatabase.driver(
                NEO4J_URI,
                auth=(NEO4J_USER, NEO4J_PASSWORD),
                notifications_min_severity="OFF",
            )
            with driver.session(database=NEO4J_DATABASE) as test_sess:
                test_sess.run("RETURN 1").consume()
            print(f"[auto_seed] Đã kết nối Neo4j tại {NEO4J_URI} (db={NEO4J_DATABASE}).", flush=True)
            break
        except Exception as exc:
            print(f"[auto_seed] Đang chờ Neo4j sẵn sàng... ({exc})", flush=True)
            if driver:
                driver.close()
                driver = None
            time.sleep(3)

    if not driver:
        raise RuntimeError(f"Không thể kết nối Neo4j tại {NEO4J_URI} sau {max_wait_sec}s.")

    try:
        with driver.session(database=NEO4J_DATABASE) as session:
            row = session.run("MATCH (t:ThuTuc) RETURN count(t) AS cnt").single()
            cnt = int(row["cnt"]) if row else 0
    finally:
        driver.close()

    if cnt < 30:
        print(f"[auto_seed] Neo4j hiện chỉ có {cnt} nút ThuTuc -> tiến hành nạp toàn bộ 49 thủ tục...", flush=True)
        load_graph(reset=True)
        print("[auto_seed] Nạp Đồ thị tri thức Neo4j hoàn tất!", flush=True)
    else:
        print(f"[auto_seed] Neo4j đã sẵn sàng với {cnt} thủ tục. Bỏ qua bước nạp lại.", flush=True)


if __name__ == "__main__":
    wait_and_seed()
