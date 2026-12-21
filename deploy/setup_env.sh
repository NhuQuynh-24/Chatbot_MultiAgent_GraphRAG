#!/usr/bin/env bash
# Tạo .env trên server. CHỦ DỰ ÁN tự chạy, không để AI agent nhập thay.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

if [ -f .env ]; then
  echo ".env đã tồn tại, không ghi đè. Muốn sửa, dùng: nano .env"
  exit 1
fi

read -rsp "Dán GOOGLE_API_KEY (màn hình sẽ không hiện) rồi Enter: " api_key
echo
if [ -z "$api_key" ]; then
  echo "Chưa nhập API key, dừng."
  exit 1
fi
read -rp "GOOGLE_CLIENT_ID (không dùng đăng nhập Google thì Enter): " client_id

{
  echo "NEO4J_USER=neo4j"
  echo "NEO4J_PASSWORD=$(openssl rand -hex 24)"
  echo "AUTH_SECRET_KEY=$(openssl rand -hex 32)"
  grep -E '^(LLM_PROVIDER|GEMINI_MODEL|GEMINI_EMBEDDING_MODEL)=' .env.example
  echo "GOOGLE_API_KEY=$api_key"
  echo "GOOGLE_CLIENT_ID=$client_id"
} | tr -d '\r' > .env

echo "Đã tạo .env (chỉ user hiện tại đọc được)."
