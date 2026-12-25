# Hệ thống Chatbot AI Multi-Agent kết hợp GraphRAG hỗ trợ Thủ tục Hành chính công

**Đề tài Khóa luận Tốt nghiệp:** Nghiên cứu và phát triển hệ thống Multi-Agent kết hợp GraphRAG hỗ trợ tra cứu, kiểm tra thành phần hồ sơ và hướng dẫn thực hiện thủ tục hành chính công.  
**Sinh viên thực hiện:** Nông Như Quỳnh (`DTC235200638`) — Đại học Công nghệ Thông tin và Truyền thông (ICTU).  
**Phạm vi dữ liệu chính thức:** **49 thủ tục hành chính** từ Cổng Dịch vụ công Quốc gia (`dichvucong.gov.vn`), gồm **39 thủ tục Hộ tịch**, **8 thủ tục Cư trú** (hợp nhất theo Thông tư `116/2026/TT-BCA`) và **2 thủ tục Liên thông Hộ tịch – Cư trú** — tương ứng **1.265 nút**, **2.429 quan hệ** trong Neo4j, **34 văn bản pháp lý** và **305 đoạn chỉ mục Vector** (3.072 chiều).

---

## Triển khai Trực tuyến (AWS EC2 + HTTPS)

- **Giao diện Chatbot Web (Người dùng):** https://chatbot.quinmon.id.vn
- **Trung tâm Quản trị Cập nhật Pháp luật (Admin):** https://chatbot.quinmon.id.vn/admin.php

---

## Tính năng & Kiến trúc nổi bật

1. **Multi-Agent (LangGraph) kết hợp GraphRAG 2-hop:**
   - **Bộ điều phối (Router/Supervisor):** Phân loại ý định (*tra cứu, kiểm tra hồ sơ, hướng dẫn thực hiện, xã giao, ngoài phạm vi*) và chặn câu hỏi ngoài phạm vi với 0 lượt gọi Tool.
   - **3 Agent chuyên biệt + 4 Tools chuẩn Tool Calling:** *Agent Tra cứu*, *Agent Kiểm tra thành phần hồ sơ* (chủ động hỏi lại khi thiếu nhánh trường hợp), và *Agent Hướng dẫn thực hiện*.
   - **GraphRAG Hybrid:** Kết hợp tìm kiếm ngữ nghĩa Vector Embedding (`gemini-embedding-001`) + từ khóa BM25 (RRF) + truy vấn Đồ thị tri thức **Neo4j 5.25** mở rộng 2-hop (`LIEN_QUAN_DEN`, `LIEN_THONG_VOI`, `LA_KET_QUA_CUA`, `YEU_CAU_BO_SUNG`).
2. **Giao diện Web DVCQG hiện đại (PHP + HTML/CSS/JS):**
   - Tông màu Đỏ thẫm – Vàng kim – Trắng ngà chuẩn Cổng DVCQG, hỗ trợ **Chế độ Sáng/Tối**, menu kéo trượt dọc tối ưu cho điện thoại.
   - **Đăng nhập Google OAuth 2.0** và tài khoản Email/Mật khẩu, lưu lịch sử hội thoại bền vững bằng **SQLite**.
   - Hiệu ứng hiển thị câu trả lời tuần tự (*typewriter*), đọc văn bản tiếng Việt (*Web Speech TTS*), thẻ trích dẫn nguồn pháp lý và hộp **Xem luồng suy luận** minh bạch.
   - Cho phép chuyển đổi so sánh trực tiếp **4 kiến trúc**: *Multi-Agent + GraphRAG*, *GraphRAG*, *Single-Agent*, và *RAG truyền thống*.
3. **Trung tâm Quản trị & Tự động Cập nhật Luật mới (`admin.php`):**
   - **Lập lịch tự động theo giờ Việt Nam (UTC+7)** hoặc chạy **Thủ công / Kiểm tra thử (Dry-run)** để đối chiếu thay đổi với Cổng DVCQG.
   - **VN Collector Agent** (`src/ingestion/vn_collector.py` + `deploy/start_vn_collector.bat`): Trạm kéo dữ liệu chạy từ IP Việt Nam, nén Gzip (~150 KB) đẩy về AWS EC2 qua HTTPS có xác thực Token — giải quyết triệt để cơ chế Geo-blocking của `dichvucong.gov.vn` đối với máy chủ đám mây ở nước ngoài.
   - **Cập nhật Vector Index tăng dần (Incremental):** So sánh thay đổi không nhạy thứ tự mảng, chỉ gọi Gemini Embedding lại đúng các đoạn thay đổi để tiết kiệm quota, tự động nạp lại Neo4j và lưu lịch sử chi tiết.
   - **Chỉnh sửa thủ tục bằng tay trực tiếp:** Cho phép Quản trị viên sửa nhanh giấy tờ, lệ phí, thời hạn, trình tự hoặc căn cứ pháp lý của từng thủ tục và đồng bộ tức thời vào Vector Index + Neo4j.

---

## Kết quả Thực nghiệm Nổi bật

Đánh giá trên bộ kiểm thử chuẩn **55 câu hỏi** (`data/eval/benchmark_55.json`, chi tiết tại [docs/03_ket_qua_thuc_nghiem.md](docs/03_ket_qua_thuc_nghiem.md)):

| Hệ thống | Recall@5 | MRR | F1-score | Dẫn nguồn pháp lý | Chặn ngoài phạm vi |
| :--- | :---: | :---: | :---: | :---: | :---: |
| RAG truyền thống (Baseline) | 0.853 | 0.912 | 0.940 | 100% | 100% |
| GraphRAG (Hybrid + Neo4j 2-hop) | 0.951 | 1.000 | 0.957 | 100% | 100% |
| Single-Agent (1 Agent + 4 Tools) | 0.931 | 1.000 | 0.923 | 100% | 100% |
| **Multi-Agent + GraphRAG (Đề xuất)** | **0.971** | **0.971** | **0.980** | **100%** | **100%** |

- Truy xuất toàn bộ 50 câu trong phạm vi sau tinh chỉnh: GraphRAG đạt **Recall@5 = 0.980** (+0.110 so với RAG truyền thống), nhóm Suy luận nhiều bước đạt **0.944** (+0.180).
- Chất lượng trích xuất thực thể vào Neo4j trên 10 thủ tục mẫu: **100%** khớp Giấy tờ (216/216) và Căn cứ pháp lý (100/100).

---

## Khởi chạy nhanh bằng Docker Compose (Khuyên dùng)

```bash
# 1. Sao chép file cấu hình và điền GOOGLE_API_KEY (+ GOOGLE_CLIENT_ID, ADMIN_EMAILS nếu cần)
cp .env.example .env

# 2. Khởi chạy trọn bộ 3 dịch vụ (Neo4j + FastAPI AI + Web PHP)
docker compose up -d --build
```

- **Giao diện Web Chatbot (PHP):** http://localhost:8080
- **Trang Quản trị Cập nhật Pháp luật:** http://localhost:8080/admin.php
- **FastAPI & Tài liệu Swagger:** http://localhost:8000/docs
- **Neo4j Browser:** http://localhost:7474 (`bolt://localhost:7687`, `neo4j` / `password123`)

### Đồng bộ dữ liệu mới từ Cổng DVCQG
- **Trên máy Windows tại Việt Nam kết nối lên AWS EC2:** Nhấp đúp [deploy/start_vn_collector.bat](deploy/start_vn_collector.bat) (lần đầu dán Mã kết nối lấy từ trang Admin) → mở `admin.php` bấm **Kéo & Cập nhật luật mới ngay** hoặc bật lịch tự động.
- **Chạy trực tiếp bằng dòng lệnh (CLI):**
  ```bash
  python -m src.ingestion.sync_dvcqg            # Kéo & cập nhật ngay các thủ tục thay đổi
  python -m src.ingestion.sync_dvcqg --dry-run  # Chỉ kiểm tra thay đổi, không ghi đè
  ```

Xem hướng dẫn chi tiết cài đặt, triển khai, quản trị cập nhật luật và chạy thực nghiệm tại [docs/04_huong_dan_cai_dat_va_su_dung.md](docs/04_huong_dan_cai_dat_va_su_dung.md).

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
│   └── eval/                       # Bộ kiểm thử chuẩn 55 câu hỏi & kết quả thực nghiệm
├── src/
│   ├── config.py                   # Cấu hình Neo4j, Gemini API, Google OAuth, Admin & SQLite
│   ├── llm.py                      # Wrapper Gemini API & Embedding (có cơ chế fallback)
│   ├── prompts.py                  # Hệ thống Prompt cho Router, 3 Agent & tổng hợp dẫn nguồn
│   ├── ingestion/
│   │   ├── fetch_dvcqg.py          # Kéo dữ liệu chi tiết từ API Cổng DVCQG
│   │   ├── normalize.py            # Chuẩn hóa cấu trúc thủ tục & ánh xạ liên kết chéo
│   │   ├── load_neo4j.py           # Nạp Đồ thị tri thức Neo4j (6 loại nút, 9 loại quan hệ)
│   │   ├── build_vector_index.py   # Tạo Vector Index tăng dần bằng Gemini Embedding
│   │   ├── auto_seed.py            # Tự động nạp Neo4j khi khởi động container lần đầu
│   │   ├── sync_dvcqg.py           # Pipeline đồng bộ DVCQG, so sánh diff, hàng đợi Collector & sửa thủ công
│   │   └── vn_collector.py         # VN Collector Agent chạy từ IP Việt Nam đẩy gói nén lên EC2
│   ├── rag/                        # Hybrid Vector + BM25 (RRF) & Baseline RAG
│   ├── graphrag/                   # Neo4j Cypher Client & GraphRAG 2-hop
│   ├── tools/                      # 4 Tools chuẩn Tool Calling (PI 2.2 & PI 3.3)
│   ├── agents/                     # LangGraph Multi-Agent (Router + 3 Agent) & Single-Agent baseline
│   └── api/                        # FastAPI backend (`main.py`, Scheduler) & SQLite (`db.py`)
├── web_php/                        # Giao diện Web PHP (Chatbot `index.php`, Quản trị `admin.php`, `api_proxy.php`)
│   └── assets/                     # CSS DVCQG Sáng/Tối, `app.js`, `admin.js`, `emblem.png`, `bot-avatar.png`
├── deploy/                         # Cấu hình Nginx HTTPS, Docker Compose production, `update.sh`, `sync_data.sh`, `start_vn_collector.bat`
├── eval/                           # Script đánh giá trích xuất mẫu (PI 3.1) & thực nghiệm 4 hệ thống (PI 4.1)
├── Dockerfile.api
├── Dockerfile.web
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
