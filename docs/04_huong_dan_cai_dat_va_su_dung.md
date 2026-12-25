# Hướng dẫn Cài đặt, Triển khai, Quản trị & Sử dụng Hệ thống (PI 4.2 & PI 3.4)

Tài liệu này hướng dẫn chi tiết cách cài đặt bằng **Docker Compose** (khuyên dùng) hoặc môi trường phát triển cục bộ, hướng dẫn sử dụng giao diện Web Chatbot, vận hành **Trung tâm Quản trị Tự động Cập nhật Luật mới từ Cổng DVCQG** (kèm **VN Collector Agent**), 3 kịch bản minh họa suy luận nhiều bước và cách chạy lại bộ thực nghiệm.

---

## 1. Hệ thống Triển khai Trực tuyến (Production AWS EC2)

Hệ thống đã được triển khai thực tế trên máy chủ **AWS EC2 (Docker Compose + Nginx + SSL Let's Encrypt)**:
- **Trang Chatbot cho người dân:** https://chatbot.quinmon.id.vn
- **Trang Quản trị Cập nhật Pháp luật (dành cho Quản trị viên):** https://chatbot.quinmon.id.vn/admin.php

---

## 2. Yêu cầu hệ thống khi cài đặt cục bộ / máy chủ mới

- **Cách 1 — Chạy bằng Docker (Khuyên dùng):**
  - Đã cài **Docker Desktop** (Windows/macOS) hoặc **Docker Engine + Docker Compose** (Linux).
  - Một **Gemini API Key** (miễn phí tại https://aistudio.google.com/apikey).
  - *(Tùy chọn)* **Google OAuth 2.0 Web Client ID** (tại Google Cloud Console) nếu muốn bật đăng nhập bằng tài khoản Google.
- **Cách 2 — Chạy phát triển cục bộ (Local Dev):**
  - Python 3.11+ (khuyến nghị 3.13), PHP 8.0+ (XAMPP/Laragon), và Docker để chạy Neo4j.

---

## 3. Cài đặt & Chạy bằng Docker Compose (1 lệnh duy nhất)

### Bước 1: Tạo file cấu hình `.env`
Sao chép file mẫu `.env.example` thành `.env` tại thư mục gốc dự án và điền thông tin cấu hình:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password123

LLM_PROVIDER=gemini
GOOGLE_API_KEY=dien_gemini_api_key_cua_ban_vao_day
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001

# Tùy chọn: bật Đăng nhập Google OAuth 2.0
GOOGLE_CLIENT_ID=

# Danh sách email được cấp quyền truy cập trang Quản trị (/admin.php), cách nhau bằng dấu phẩy
ADMIN_EMAILS=admin@example.com
```

### Bước 2: Khởi chạy toàn bộ 3 dịch vụ (Neo4j + FastAPI AI + Web PHP)
```bash
docker compose up -d --build
```

> **Cơ chế tự động nạp dữ liệu (`auto_seed.py`):** Khi chạy lần đầu trên máy mới, container `tthc_api` tự động chờ Neo4j sẵn sàng và nạp toàn bộ **49 thủ tục (1.265 nút, 2.429 quan hệ)** vào Neo4j mà không cần thao tác tay. Chỉ mục Vector (`305 chunks x 3.072 chiều`) cũng được đóng gói sẵn. Dữ liệu tài khoản, lịch sử chat và lịch sử cập nhật luật được lưu bền vững trong volume SQLite (`chat_db_data`).

### Bước 3: Truy cập các dịch vụ cục bộ
| Dịch vụ | Địa chỉ truy cập | Mô tả |
| :--- | :--- | :--- |
| **Giao diện Web Chatbot (PHP)** | http://localhost:8080 | Giao diện chính cho người dùng (Sáng/Tối, Google OAuth, lịch sử hội thoại, đổi 4 mô hình) |
| **Trang Quản trị Pháp luật** | http://localhost:8080/admin.php | Cấu hình tự động đồng bộ Cổng DVCQG, lịch sử cập nhật & chỉnh sửa thủ tục thủ công |
| **FastAPI & Tài liệu Swagger** | http://localhost:8000/docs | Kiểm thử trực tiếp API `/api/chat`, `/api/procedures`, `/api/health` |
| **Neo4j Browser** | http://localhost:7474 | Xem đồ thị tri thức (`bolt://localhost:7687`, `neo4j` / `password123`) |

### Dừng hệ thống (giữ nguyên dữ liệu)
```bash
docker compose down
```
*(Không dùng thêm cờ `-v` nếu muốn giữ lại toàn bộ dữ liệu Neo4j, tài khoản người dùng và lịch sử đồng bộ).*

---

## 4. Chạy phát triển cục bộ (Local Dev)

```powershell
# 1. Tạo môi trường ảo và cài thư viện Python
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Chỉ bật Neo4j bằng Docker
docker compose up -d neo4j

# 3. Nạp đồ thị Neo4j (chỉ cần chạy 1 lần)
.\.venv\Scripts\python.exe src/ingestion/load_neo4j.py

# 4. Bật FastAPI Backend (Terminal 1)
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000

# 5. Bật Web PHP (Terminal 2)
php -S 127.0.0.1:8080 -t web_php
```

---

## 5. Hướng dẫn sử dụng Giao diện Web Chatbot

1. **Đăng nhập & Lưu lịch sử:** Hỗ trợ **Đăng nhập Google** 1 chạm hoặc đăng ký/đăng nhập bằng **Email & Mật khẩu**; toàn bộ cuộc trò chuyện được tự động lưu và mở lại từ thanh bên trái.
2. **Giao diện Sáng / Tối & Di động:** Chuyển đổi nhanh chế độ **Sáng / Tối**; trên điện thoại, toàn bộ menu (tạo chat mới, đổi kiến trúc, danh mục 49 thủ tục, lịch sử) nằm gọn trong ngăn kéo trượt dọc bên trái có nút **← Thu gọn**.
3. **So sánh trực tiếp 4 kiến trúc AI:** Chọn ở mục **Kiến trúc xử lý**:
   - `Multi-Agent + GraphRAG (Chính)`: LangGraph Router + 3 Agent chuyên biệt + 4 Tools + Neo4j 2-hop.
   - `GraphRAG (Hybrid + Neo4j)`: Pipeline truy xuất kết hợp không qua Multi-Agent.
   - `Single-Agent (Baseline)`: 1 Agent duy nhất sử dụng 4 Tools.
   - `RAG truyền thống (Baseline)`: Chỉ tìm kiếm Vector đơn thuần.
4. **Trải nghiệm phản hồi trực quan:** Câu trả lời xuất hiện tuần tự như đang gõ (*typewriter*), có nút **Nghe đọc** tiếng Việt, thẻ **Nguồn trích dẫn** (thủ tục + số hiệu văn bản pháp lý) và hộp **Xem luồng suy luận** minh bạch từng bước gọi Tool.

---

## 6. Hướng dẫn Quản trị & Cập nhật Luật mới từ Cổng DVCQG (`/admin.php`)

Chỉ tài khoản có email nằm trong `ADMIN_EMAILS` mới thấy nút **Quản trị cập nhật** trên thanh bên và được phép truy cập `/admin.php`.

### 6.1. Tự động kéo & đồng bộ từ Cổng DVCQG qua VN Collector Agent
Do Cổng Dịch vụ công Quốc gia (`dichvucong.gov.vn`) áp dụng chính sách **Geo-blocking** chặn IP máy chủ nước ngoài (như AWS Singapore), hệ thống cung cấp **VN Collector Agent** chạy nhẹ trên máy Windows tại Việt Nam:

1. **Bật Collector trên máy Windows tại Việt Nam:**
   - Mở File Explorer → vào thư mục `deploy\` → nhấp đúp **`start_vn_collector.bat`**.
   - *(Chỉ lần chạy đầu tiên trên máy mới)*: Mở `admin.php` → bấm **"Sao chép Mã kết nối"** trong khung *Collector Agent Việt Nam* → dán vào cửa sổ Collector và nhấn Enter (mã sẽ tự lưu tại `.collector_token` cho các lần sau).
   - Khi cửa sổ hiện `[ONLINE] Kết nối thành công...`, thẻ trên trang `admin.php` sẽ chuyển sang **🟢 Đang kết nối (Online)**.
2. **Chạy cập nhật ngay hoặc Kiểm tra thử:**
   - Bấm **`Kéo & Cập nhật luật mới ngay`** để kéo 49 thủ tục từ `dichvucong.gov.vn` (~35–45 giây). Hệ thống so sánh chính xác từng trường (không báo đổi ảo khi API đảo thứ tự mảng): nếu không có thay đổi sẽ báo **`Không có thay đổi (0 đổi)`** và tốn **0 quota Gemini**; nếu có thủ tục thay đổi sẽ tự động lưu, **chỉ re-embed tăng dần đúng đoạn thay đổi** và nạp lại Neo4j.
   - Bấm **`Kiểm tra thay đổi (Dry-run)`** nếu chỉ muốn xem trước sự khác biệt mà không ghi đè dữ liệu.
3. **Cấu hình Lịch tự động định kỳ:**
   - Gạt công tắc **`Bật tự động kéo dữ liệu định kỳ`** → chọn chu kỳ tùy ý (*Phút / Giờ / Ngày*, VD: `7 Ngày`) và khung giờ chính xác theo giờ Việt Nam (UTC+7) → bấm **`Lưu cấu hình tự động`**.
4. **Hoặc chạy trực tiếp qua dòng lệnh (CLI):**
   ```bash
   python -m src.ingestion.sync_dvcqg            # Chạy đồng bộ trực tiếp trên máy có IP Việt Nam
   python -m src.ingestion.sync_dvcqg --dry-run  # Chỉ kiểm tra thay đổi
   bash ~/app/deploy/sync_data.sh                # Lệnh chạy nhanh trong container trên server
   ```

### 6.2. Chỉnh sửa trực tiếp 1 thủ tục bằng tay (không cần bật Collector)
1. Trên trang `/admin.php`, chuyển sang tab **`Chỉnh sửa thủ tục bằng tay (49)`**.
2. Chọn thủ tục cần cập nhật → chỉnh sửa thành phần hồ sơ, trình tự các bước, thời hạn, lệ phí, điều kiện hoặc căn cứ pháp lý và ghi chú lý do thay đổi.
3. Bấm **`Lưu & Đồng bộ ngay (Vector + Neo4j)`** — hệ thống tự động cập nhật tăng dần Vector Index, nạp lại Đồ thị tri thức Neo4j và ghi nhật ký vào bảng **Lịch sử Cập nhật Pháp luật**.

---

## 7. Minh họa 3 ví dụ Suy luận nhiều bước (PI 3.4 — Dùng cho Demo & Chương 3)

### Ví dụ 1: Đăng ký thường trú nhà thuê trọ → Xác nhận diện tích bình quân của UBND cấp xã
- **Câu hỏi:** *"Tôi thuê nhà trọ để ở thì muốn đăng ký thường trú cần điều kiện gì và có phải xin thêm giấy xác nhận nào của UBND xã không?"*
- **Luồng suy luận:** `Router (tra_cuu)` → `Agent Tra cứu` → `semantic_search_procedures` (`1.116788`) → `query_knowledge_graph("1.116788", "conditions")` → Neo4j lần theo cạnh `(:ThuTuc {1.116788})-[:LIEN_QUAN_DEN]->(:ThuTuc {1.013314})` → Tổng hợp đầy đủ điều kiện hợp đồng thuê, ý kiến chủ nhà trên CT01 và thủ tục xin xác nhận diện tích nhà ở tối thiểu tại UBND cấp xã (02 ngày làm việc).

### Ví dụ 2: Kiểm tra hồ sơ Đăng ký kết hôn → Thủ tục cần làm trước (Cấp GXN tình trạng hôn nhân)
- **Câu hỏi:** *"Tôi chuẩn bị đi đăng ký kết hôn trong nước, hiện tại tôi mới có CCCD và bản sao giấy khai sinh thì đã đủ hồ sơ chưa, còn thiếu giấy gì?"*
- **Luồng suy luận:** `Router (kiem_tra_ho_so)` → `Agent Kiểm tra hồ sơ` → `check_document_completeness("1.000894", ["CCCD", "Giấy khai sinh"])` → Neo4j lần theo cạnh `(:ThuTuc {1.000894})-[:YEU_CAU_GIAY_TO]->(:GiayTo)-[:LA_KET_QUA_CUA]->(:ThuTuc {1.004873})` → Báo thiếu Tờ khai & Giấy xác nhận tình trạng hôn nhân, đồng thời hướng dẫn làm trước thủ tục `1.004873` tại UBND cấp xã (03 ngày làm việc).

### Ví dụ 3: Hội thoại đa lượt xử lý thiếu thông tin (Hỏi lại → Ghi nhớ ngữ cảnh)
- **Lượt 1:** *"Tôi muốn đăng ký thường trú, hiện tôi có tờ khai CT01 và CCCD rồi thì đã đủ chưa?"* → `Agent Kiểm tra hồ sơ` phát hiện thủ tục `1.116788` có nhiều nhánh chỗ ở nên báo chưa đủ và **chủ động hỏi lại** (*nhà chính chủ / thuê trọ / về ở với người thân*).
- **Lượt 2:** *"Tôi đang ở nhà thuê trọ nhé, vậy tôi còn thiếu chính xác những giấy gì?"* → Hệ thống ghi nhớ `CT01 + CCCD` từ Lượt 1, đối chiếu đúng nhánh nhà thuê và liệt kê chính xác giấy tờ còn thiếu kèm căn cứ `68/2020/QH14`, `154/2024/NĐ-CP`, `116/2026/TT-BCA`.

---

## 8. Chạy lại bộ thực nghiệm đánh giá (PI 4.1)

```powershell
# Kiểm tra chất lượng trích xuất tập mẫu 10 thủ tục (PI 3.1)
.\.venv\Scripts\python.exe eval/eval_extraction.py

# Đánh giá Truy xuất 50 câu trong phạm vi (Recall@1/3/5, MRR)
.\.venv\Scripts\python.exe eval/run_benchmark.py --retrieval-only

# Chạy End-to-End 4 hệ thống (có checkpoint tự tiếp tục, đổi --e2e-size 55 để chạy toàn bộ 55 câu)
.\.venv\Scripts\python.exe eval/run_benchmark.py --e2e-size 20
```
