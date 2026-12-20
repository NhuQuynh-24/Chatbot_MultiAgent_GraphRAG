# Dockerfile triển khai Cloud (1 container chạy cả FastAPI AI + Web PHP)
# Tương thích trực tiếp với Hugging Face Spaces (Docker, 16 GB RAM Free, cổng 7860)
# và Render.com (tự nhận biến PORT), kết nối Neo4j AuraDB Free qua biến môi trường.

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    API_BASE_URL=http://127.0.0.1:8000 \
    CHAT_DB_PATH=/app/data/chat_history.db \
    PHP_CLI_SERVER_WORKERS=4

# Cài PHP CLI + cURL extension + ca-certificates (cho TLS Neo4j AuraDB)
RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates php-cli php-curl curl && \
    rm -rf /var/lib/apt/lists/*

# Tạo user thường UID 1000 (bắt buộc theo chuẩn bảo mật Hugging Face Spaces)
RUN useradd -m -u 1000 user

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY data/processed/ ./data/processed/
COPY web_php/ ./web_php/
COPY start_cloud.sh ./start_cloud.sh

# Chuyển line ending CRLF -> LF (an toàn khi đẩy từ Windows) và cấp quyền chạy
RUN sed -i 's/\r$//' /app/start_cloud.sh && \
    chmod +x /app/start_cloud.sh && \
    mkdir -p /app/data && \
    chown -R user:user /app

USER user

EXPOSE 7860

CMD ["/app/start_cloud.sh"]
