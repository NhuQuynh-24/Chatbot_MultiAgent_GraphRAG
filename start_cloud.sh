#!/usr/bin/env bash
set -e

echo "[cloud] Kiểm tra và tự động nạp Đồ thị tri thức Neo4j AuraDB (nếu trống)..."
python -m src.ingestion.auto_seed || echo "[cloud][WARN] Bỏ qua auto_seed (kiểm tra lại NEO4J_URI/NEO4J_PASSWORD trong Secrets)."

echo "[cloud] Khởi động FastAPI AI Backend trên 127.0.0.1:8000..."
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

# Chờ FastAPI sẵn sàng tối đa 25 giây
for i in $(seq 1 25); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "[cloud] FastAPI đã sẵn sàng!"
    break
  fi
  sleep 1
done

LISTEN_PORT="${PORT:-7860}"
echo "[cloud] Khởi động Giao diện Web PHP trên 0.0.0.0:${LISTEN_PORT} (4 workers)..."
exec php -S "0.0.0.0:${LISTEN_PORT}" -t /app/web_php
