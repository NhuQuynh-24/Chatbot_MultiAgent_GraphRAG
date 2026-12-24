#!/usr/bin/env bash
set -euo pipefail

# Lệnh 1 dòng chạy đồng bộ dữ liệu pháp luật mới nhất từ Cổng DVCQG vào container tthc_api trên EC2.
# Ví dụ:
#   bash ~/app/deploy/sync_data.sh
#   bash ~/app/deploy/sync_data.sh --dry-run
#   bash ~/app/deploy/sync_data.sh --force

docker exec tthc_api python -m src.ingestion.sync_dvcqg --trigger cli "$@"
