#!/usr/bin/env bash
# Kéo code mới từ GitHub và chạy lại web.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --remove-orphans
docker image prune -f
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
