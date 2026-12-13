# Hệ thống Chatbot AI Multi-Agent kết hợp GraphRAG hỗ trợ Thủ tục Hành chính công

**Đề tài:** Nghiên cứu và phát triển hệ thống Multi-Agent kết hợp GraphRAG hỗ trợ tra cứu, kiểm tra thành phần hồ sơ và hướng dẫn thực hiện thủ tục hành chính công.  
**Phạm vi lĩnh vực:** Hộ tịch (39 thủ tục), Cư trú (8 thủ tục hợp nhất theo TT `116/2026/TT-BCA`), Liên thông Hộ tịch – Cư trú (2 thủ tục) — tổng **49 thủ tục chính thức** cập nhật từ Cổng Dịch vụ công Quốc gia.

---

## Khởi chạy nhanh bằng Docker Compose (Khuyên dùng)

```bash
# 1. Sao chép file cấu hình và điền GOOGLE_API_KEY (+ GOOGLE_CLIENT_ID nếu bật Google OAuth)
cp .env.example .env

# 2. Khởi chạy trọn bộ 3 dịch vụ (Neo4j + FastAPI AI + Web PHP)
docker compose up -d --build
```

- **Giao diện Web Chatbot (PHP — Sáng/Tối + Đăng nhập Google & Email):** http://localhost:8080
- **API Service & Tài liệu Swagger:** http://localhost:8000/docs
- **Neo4j Browser (Đồ thị tri thức):** http://localhost:7474 (`bolt://localhost:7687`, `neo4j` / `password123`)

Xem hướng dẫn chi tiết cài đặt, sử dụng và chạy thực nghiệm tại [docs/04_huong_dan_cai_dat_va_su_dung.md](docs/04_huong_dan_cai_dat_va_su_dung.md).

---

## Cấu trúc thư mục dự án

```text
Chatbot_MultiAgent_GraphRAG/
├── docs/                           # Tài liệu thiết kế, Cypher mẫu, kết quả thực nghiệm & hướng dẫn
│   ├── 01_phan_tich_va_thiet_ke.md
│   ├── 02_truy_van_cypher_mau.cypher
│   ├── 03_ket_qua_thuc_nghiem.md
│   └── 04_huong_dan_cai_dat_va_su_dung.md
├── data/
│   ├── raw/                        # Danh mục & 49 file JSON gốc tải từ Cổng DVCQG
│   ├── processed/                  # 49 thủ tục chuẩn hóa, 34 văn bản pháp lý & Vector Index (305 chunks)
│   └── eval/                       # Bộ test chuẩn 55 câu hỏi & kết quả thực nghiệm
├── src/
│   ├── config.py                   # Cấu hình Neo4j, Gemini API, Google OAuth & SQLite
│   ├── llm.py                      # Wrapper Gemini Interactions API & Embedding (có fallback)
│   ├── prompts.py                  # Hệ thống Prompt cho Router, 3 Agent & tổng hợp dẫn nguồn
│   ├── ingestion/                  # Tải DVCQG, chuẩn hóa, nạp Neo4j (auto_seed) & tạo Vector Index
│   ├── rag/                        # Vector Store (Hybrid BM25+Vector RRF) & Baseline RAG
│   ├── graphrag/                   # Neo4j Cypher Client & GraphRAG 2-hop
│   ├── tools/                      # 4 Tools chuẩn Tool Calling (PI 2.2 & PI 3.3)
│   ├── agents/                     # LangGraph Multi-Agent (Router + 3 Agent) & Single-Agent baseline
│   └── api/                        # FastAPI backend (`main.py`) & SQLite lịch sử chat (`db.py`)
├── web_php/                        # Giao diện Web Chatbot PHP (Sáng/Tối, Google OAuth, Lịch sử)
├── eval/                           # Script đánh giá trích xuất mẫu (PI 3.1) & thực nghiệm 4 hệ thống (PI 4.1)
├── Dockerfile.api
├── Dockerfile.web
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
