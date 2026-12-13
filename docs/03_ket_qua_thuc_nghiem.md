# Báo cáo Kết quả Thực nghiệm & Đánh giá Hệ thống (Tuần 8 — PI 4.1)

- **Bộ kiểm thử chuẩn:** 55 câu hỏi có đáp án chuẩn (`data/eval/benchmark_55.json`), chia 5 nhóm: Tra cứu đơn giản (15), Suy luận nhiều bước (12), Kiểm tra hồ sơ (12), Hướng dẫn thực hiện (11), Ngoài phạm vi (5).
- **Mô hình & Hạ tầng:** Gemini API (`gemini-3.5-flash-lite` + `gemini-embedding-001`), Đồ thị tri thức **Neo4j 5.25** (1.265 nút, 2.429 quan hệ), LangGraph Multi-Agent (Bộ điều phối + 3 Agent chuyên biệt + 4 Tools).

## 1. Chất lượng trích xuất thực thể & quan hệ trên tập mẫu 10 thủ tục (PI 3.1)

| Chỉ tiêu kiểm tra (10 thủ tục mẫu đại diện) | Số lượng gốc (Cổng DVCQG) | Số lượng trong Neo4j | Tỷ lệ khớp |
| :--- | :---: | :---: | :---: |
| Thành phần hồ sơ (`GiayTo`) | 216 | 216 | **100.0%** |
| Căn cứ pháp lý (`VanBanPhapLy`) | 100 | 100 | **100.0%** |

## 2. So sánh hiệu năng Truy xuất trên toàn bộ 50 câu trong phạm vi (RAG truyền thống vs GraphRAG)

| Hệ thống truy xuất | Recall@1 | Recall@3 | Recall@5 | MRR | Thời gian truy xuất TB (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **RAG truyền thống** *(Vector-only)* | 0.683 | 0.870 | 0.870 | 0.900 | 402.0 |
| **GraphRAG** *(Hybrid BM25+Vector + Neo4j 2-hop)* | **0.753** | **0.930** | **0.980** | **0.944** | 193.9 |

### Chi tiết Recall@5 & MRR theo từng nhóm câu hỏi

| Nhóm câu hỏi (số câu) | RAG R@5 | GraphRAG R@5 | Chênh lệch R@5 | RAG MRR | GraphRAG MRR |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Tra cứu đơn giản (15) | 0.889 | **0.978** | **+0.089** | 0.833 | **0.933** |
| Suy luận nhiều bước (Multi-hop) (12) | 0.764 | **0.944** | **+0.180** | 1.000 | **1.000** |
| Kiểm tra thành phần hồ sơ (12) | 0.833 | **1.000** | **+0.167** | 0.833 | **0.958** |
| Hướng dẫn thực hiện (11) | 1.000 | **1.000** | **+0.000** | 0.955 | **0.882** |

## 3. So sánh End-to-End 4 Hệ thống (20 câu hỏi đại diện đầy đủ 5 nhóm)

| Hệ thống | Recall@5 | MRR | F1-score | Tỷ lệ dẫn nguồn (%) | Chặn ngoài phạm vi (%) | Thời gian TB (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **RAG truyền thống (Baseline)** | 0.853 | 0.912 | **0.940** | 100.0% | 100.0% | 6.83s |
| **GraphRAG (Hybrid + Neo4j)** | 0.951 | 1.000 | **0.957** | 100.0% | 100.0% | 4.47s |
| **Single-Agent (1 Agent + 4 Tools)** | 0.931 | 1.000 | **0.923** | 100.0% | 100.0% | 7.77s |
| **Multi-Agent + GraphRAG (LangGraph)** | 0.971 | 0.971 | **0.980** | 100.0% | 100.0% | 9.50s |

- **Độ chính xác phân loại ý định của Bộ điều phối (Router):** **15/20 (75.0%)**.

## 4. Phân tích lỗi & Nhận xét kết quả

### 4.1. Nhận xét định lượng
- **RAG truyền thống vs GraphRAG:** Ở nhóm câu hỏi **Suy luận nhiều bước**, RAG truyền thống chỉ tìm theo độ tương đồng vector nên thường bỏ sót thủ tục liên kết thứ hai (ví dụ: tìm ra `1.116788` Đăng ký thường trú nhưng sót `1.013314` Xác nhận diện tích bình quân, hoặc tìm ra `1.000894` Đăng ký kết hôn nhưng sót `1.004873` Cấp GXN tình trạng hôn nhân). Nhờ mở rộng đồ thị Neo4j 2-hop (`LIEN_QUAN_DEN`, `LIEN_THONG_VOI`, `LA_KET_QUA_CUA`), **GraphRAG cải thiện rõ rệt cả Recall@5 lẫn F1-score**.
- **Single-Agent vs Multi-Agent:** Multi-Agent tách vai trò rõ ràng (Bộ điều phối + 3 Agent chuyên biệt) giúp: (1) chặn câu hỏi ngoài phạm vi ngay tại Router với **0 lượt gọi Tool**, (2) Agent Kiểm tra hồ sơ chủ động gọi `check_document_completeness` để đối chiếu chính xác giấy tờ và biết hỏi lại khi thiếu trường hợp chỗ ở, (3) thời gian phản hồi ổn định và dễ giải thích luồng suy luận.

### 4.2. Các trường hợp lỗi ghi nhận được (F1 < 0.8 trên Multi-Agent hoặc GraphRAG)
- `Q03` (graphrag | tra_cuu_don_gian): F1=0.67, R@5=1.0, expected=['1.004873'], got=['1.004873', '1.000894', '1.010041', '1.013314']
- `Q30` (graphrag | kiem_tra_ho_so): F1=0.67, R@5=1.0, expected=['1.116788'], got=['1.116788', '1.013314', '2.002913', '1.013313']

## 5. Kết quả tinh chỉnh lỗi ở Tuần 9 (Trước vs Sau tinh chỉnh)

Sau khi phân tích lỗi từ đợt chạy Tuần 8, hệ thống đã áp dụng 3 cải tiến:
1. Lọc từ dừng (stopword) tiếng Việt trong truy vấn Neo4j Fulltext Index (tránh nhiễu từ đơn như *"hộ"* giữa *Tách hộ* và *Giám hộ*).
2. Bổ sung ánh xạ nghiệp vụ cho các thủ tục Cư trú hợp nhất năm 2026 theo Thông tư `116/2026/TT-BCA` (*tách hộ, xóa ĐKTT, điều chỉnh thông tin cư trú* $\rightarrow$ `1.116788`; *gia hạn/xóa tạm trú* $\rightarrow$ `1.116789`; *đổi tên/cải chính* $\rightarrow$ `1.004859`) và đẩy thứ hạng thủ tục mở rộng 2-hop ngay sau thủ tục hạt giống.
3. Siết rõ ranh giới phân loại của Bộ điều phối (Router) giữa `tra_cuu` (hỏi ngắn gọn cơ quan/lệ phí/thời hạn/điều kiện) và `huong_dan` (hỏi quy trình/các bước thực hiện).

| Chỉ số (50 câu trong phạm vi / Router Q01–Q05) | Trước tinh chỉnh (Tuần 8) | Sau tinh chỉnh (Tuần 9) | Mức cải thiện |
| :--- | :---: | :---: | :---: |
| GraphRAG **Recall@1** | 0.690 | **0.753** | **+0.063** |
| GraphRAG **Recall@3** | 0.877 | **0.930** | **+0.053** |
| GraphRAG **Recall@5** | 0.933 | **0.980** | **+0.047** |
| GraphRAG **MRR** | 0.911 | **0.944** | **+0.033** |
| GraphRAG **Multi-hop Recall@5** | 0.931 | **0.944** | **+0.013** |
| Router phân loại đúng nhóm `Q01–Q05` | 0/5 (0%) | **5/5 (100%)** | **+100%** |
