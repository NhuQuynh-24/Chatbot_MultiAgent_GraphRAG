# Hướng dẫn Cài đặt, Triển khai & Sử dụng Hệ thống (PI 4.2 & PI 3.4)

Tài liệu này hướng dẫn cách cài đặt, chạy thử trên máy mới bằng **Docker Compose** (khuyên dùng) hoặc môi trường phát triển cục bộ, cùng hướng dẫn sử dụng giao diện Web Chatbot và 3 kịch bản minh họa suy luận nhiều bước.

---

## 1. Yêu cầu hệ thống

- **Cách 1 — Chạy bằng Docker (khuyên dùng khi triển khai trên máy khác):**
  - Đã cài **Docker Desktop** (Windows/macOS) hoặc **Docker Engine + Docker Compose** (Linux).
  - Một **Gemini API Key** miễn phí lấy từ https://aistudio.google.com/apikey.
- **Cách 2 — Chạy phát triển cục bộ (Local Dev):**
  - Python 3.11+ (khuyến nghị 3.13), PHP 8.0+ (XAMPP/Laragon), và Docker để chạy Neo4j.

---

## 2. Cài đặt & Chạy bằng Docker Compose (1 lệnh duy nhất — Khuyên dùng)

### Bước 1: Tạo file cấu hình `.env`
Sao chép file mẫu `.env.example` thành `.env` tại thư mục gốc dự án và điền `GOOGLE_API_KEY` của bạn:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password123

LLM_PROVIDER=gemini
GOOGLE_API_KEY=dien_gemini_api_key_cua_ban_vao_day
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
```

### Bước 2: Khởi chạy toàn bộ 3 dịch vụ (Neo4j + FastAPI AI + Web PHP)
Mở Terminal / PowerShell tại thư mục gốc dự án và chạy:

```bash
docker compose up -d --build
```

> **Cơ chế tự động nạp dữ liệu (`auto_seed.py`):** Khi chạy lần đầu trên máy mới, container `tthc_api` sẽ tự động chờ Neo4j sẵn sàng và nạp toàn bộ **49 thủ tục (1.265 nút, 2.429 quan hệ)** từ `data/processed/procedures.json` vào Neo4j mà không cần thao tác thủ công. Chỉ mục Vector (`305 chunks x 3.072 chiều`) cũng đã được đóng gói sẵn trong image.

### Bước 3: Truy cập các dịch vụ
| Dịch vụ | Địa chỉ truy cập | Mô tả |
| :--- | :--- | :--- |
| **Giao diện Web Chatbot (PHP)** | http://localhost:8080 | Giao diện tương tác chính (có chế độ Sáng/Tối, đổi 4 mô hình, xem luồng suy luận) |
| **FastAPI & Tài liệu API Swagger** | http://localhost:8000/docs | Kiểm thử trực tiếp API `/api/chat`, `/api/procedures`, `/api/health` |
| **Neo4j Browser (Đồ thị tri thức)** | http://localhost:7474 | Xem đồ thị trực quan (`bolt://localhost:7687`, user: `neo4j`, pass: `password123`) |

### Dừng hệ thống
```bash
docker compose down
```
*(Dữ liệu Neo4j được giữ lại trong volume `neo4j_data`; thêm `-v` nếu muốn xóa sạch volume).*

---

## 3. Chạy phát triển cục bộ (không cần build image API/Web)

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

# 5. Bật Web PHP bằng XAMPP PHP (Terminal 2)
& "C:\xampp\php\php.exe" -S 127.0.0.1:8080 -t web_php
```

---

## 4. Hướng dẫn sử dụng Giao diện Chatbot Web

1. **Chuyển chế độ Sáng / Tối:** Bấm nút **🌙 Chế độ tối / ☀️ Chế độ sáng** ở góc trên bên phải (hệ thống tự lưu lựa chọn).
2. **Thu gọn thanh bên:** Bấm nút **☰** ở góc trên bên trái để mở rộng không gian đọc.
3. **So sánh trực tiếp 4 kiến trúc:** Chọn ở mục **Kiến trúc xử lý** bên thanh trái:
   - `Multi-Agent + GraphRAG (Chính)`: Hệ thống hoàn chỉnh dùng LangGraph + 4 Tools + Neo4j.
   - `GraphRAG (Hybrid + Neo4j)`: Pipeline truy xuất kết hợp không qua Multi-Agent.
   - `Single-Agent (Baseline)`: 1 Agent duy nhất ôm hết 4 Tools.
   - `RAG truyền thống (Baseline)`: Chỉ dùng tìm kiếm Vector.
4. **Tra cứu nhanh 49 thủ tục:** Lọc theo *Hộ tịch / Cư trú / Liên thông* hoặc gõ tìm kiếm ở thanh bên trái, bấm vào một thủ tục để điền nhanh câu hỏi mẫu.
5. **Xem minh bạch suy luận & nguồn pháp lý:** Dưới mỗi câu trả lời đều hiển thị chip **Căn cứ pháp lý**, link **Nguồn Cổng DVCQG** và hộp **🧠 Xem luồng suy luận** (ghi rõ Router, Agent, Tools đã gọi và quan hệ đồ thị 2-hop).

---

## 5. Minh họa 3 ví dụ Suy luận nhiều bước (PI 3.4 — Dùng cho Demo & Chương 3)

### Ví dụ 1: Đăng ký thường trú nhà thuê trọ $\rightarrow$ Xác nhận diện tích bình quân của UBND cấp xã
- **Câu hỏi:** *"Tôi thuê nhà trọ để ở thì muốn đăng ký thường trú cần điều kiện gì và có phải xin thêm giấy xác nhận nào của UBND xã không?"*
- **Luồng suy luận:** `Router (tra_cuu)` $\rightarrow$ `Agent Tra cứu` $\rightarrow$ `semantic_search_procedures` (tìm mã `1.116788`) $\rightarrow$ `query_knowledge_graph("1.116788", "conditions")` $\rightarrow$ Neo4j lần theo cạnh `(:ThuTuc {1.116788})-[:LIEN_QUAN_DEN]->(:ThuTuc {1.013314})` $\rightarrow$ Tổng hợp đầy đủ điều kiện hợp đồng thuê công chứng, ý kiến chủ nhà trên CT01, và thủ tục xin xác nhận diện tích nhà ở tối thiểu tại UBND cấp xã (02 ngày làm việc).

### Ví dụ 2: Kiểm tra hồ sơ Đăng ký kết hôn $\rightarrow$ Thủ tục cần làm trước (Cấp GXN tình trạng hôn nhân)
- **Câu hỏi:** *"Tôi chuẩn bị đi đăng ký kết hôn trong nước, hiện tại tôi mới có CCCD và bản sao giấy khai sinh thì đã đủ hồ sơ chưa, còn thiếu giấy gì?"*
- **Luồng suy luận:** `Router (kiem_tra_ho_so)` $\rightarrow$ `Agent Kiểm tra hồ sơ` $\rightarrow$ `semantic_search_procedures` (tìm mã `1.000894`) $\rightarrow$ `check_document_completeness("1.000894", ["CCCD", "Giấy khai sinh"])` $\rightarrow$ Neo4j lần theo cạnh `(:ThuTuc {1.000894})-[:YEU_CAU_GIAY_TO]->(:GiayTo)-[:LA_KET_QUA_CUA]->(:ThuTuc {1.004873})` $\rightarrow$ Báo thiếu Tờ khai & Giấy xác nhận tình trạng hôn nhân, đồng thời chỉ rõ thủ tục `1.004873` tại UBND cấp xã (03 ngày làm việc).

### Ví dụ 3: Hội thoại đa lượt xử lý thiếu thông tin (Hỏi lại $\rightarrow$ Ghi nhớ ngữ cảnh)
- **Lượt 1:** *"Tôi muốn đăng ký thường trú, hiện tôi có tờ khai CT01 và CCCD rồi thì đã đủ chưa?"* $\rightarrow$ `Agent Kiểm tra hồ sơ` phát hiện thủ tục `1.116788` có nhiều nhánh trường hợp (`can_hoi_lai_de_lam_ro_truong_hop`) nên báo chưa đủ và **chủ động hỏi lại** là *nhà chính chủ / thuê trọ / về ở với người thân*.
- **Lượt 2:** *"Tôi đang ở nhà thuê trọ nhé, vậy tôi còn thiếu chính xác những giấy gì?"* $\rightarrow$ Hệ thống ghi nhớ `CT01 + CCCD` từ Lượt 1, đối chiếu đúng nhánh nhà thuê và liệt kê chính xác giấy tờ còn thiếu kèm căn cứ `68/2020/QH14`, `154/2024/NĐ-CP`, `116/2026/TT-BCA`.

---

## 6. Chạy lại bộ thực nghiệm đánh giá (PI 4.1)

```powershell
# Kiểm tra chất lượng trích xuất tập mẫu 10 thủ tục (PI 3.1)
.\.venv\Scripts\python.exe eval/eval_extraction.py

# Đánh giá Truy xuất 50 câu trong phạm vi (Recall@1/3/5, MRR)
.\.venv\Scripts\python.exe eval/run_benchmark.py --retrieval-only

# Chạy End-to-End 4 hệ thống (có checkpoint tự tiếp tục, đổi --e2e-size 55 để chạy toàn bộ 55 câu)
.\.venv\Scripts\python.exe eval/run_benchmark.py --e2e-size 20
```
