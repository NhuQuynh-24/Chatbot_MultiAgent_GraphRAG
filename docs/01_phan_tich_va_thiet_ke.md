# Phân tích Bài toán & Thiết kế Hệ thống (Tuần 1–2)

> Tài liệu này bám sát các chuẩn đầu ra **PI 1.1, PI 1.2, PI 1.3, PI 2.1, PI 2.2** trong đề cương để vừa làm khung lập trình, vừa sử dụng trực tiếp cho **Chương 2** của quyển báo cáo.

---

## 1. Phạm vi bài toán (PI 1.1)

- **Lĩnh vực tập trung (2 lĩnh vực + Liên thông):**
  1. **Hộ tịch** (**39 thủ tục chính thức**: khai sinh, kết hôn, xác nhận tình trạng hôn nhân, khai tử, nhận cha mẹ con, cải chính hộ tịch, giám hộ, ghi vào sổ hộ tịch, cấp bản sao trích lục — bao gồm cả nhóm có yếu tố nước ngoài, lưu động, khu vực biên giới...).
  2. **Cư trú** (**8 thủ tục chính thức** đã hợp nhất theo Thông tư `116/2026/TT-BCA`: đăng ký thường trú, đăng ký tạm trú, thông báo lưu trú, khai báo tạm vắng, xác nhận thông tin về cư trú, xác nhận diện tích nhà ở tối thiểu, xác nhận nơi đậu đỗ phương tiện, khai báo thông tin cư trú).
  3. **Liên thông Hộ tịch – Cư trú** (**2 thủ tục**: liên thông điện tử đăng ký khai sinh – đăng ký thường trú – cấp thẻ BHYT; liên thông điện tử đăng ký khai tử – xóa đăng ký thường trú – trợ cấp mai táng).
- **Tổng quy mô dữ liệu chuẩn hóa:** **49 thủ tục chính thức** kèm **34 văn bản pháp lý** căn cứ (Luật, Nghị định, Thông tư) thu thập trực tiếp từ Cổng Dịch vụ công Quốc gia (`dichvucong.gov.vn`), xây dựng thành Đồ thị tri thức **Neo4j 5.25** gồm **1.265 nút** và **2.429 quan hệ**, cùng **305 đoạn chỉ mục Vector** (3.072 chiều).
- **Nhóm câu hỏi hỗ trợ:** Thành phần hồ sơ, điều kiện thực hiện, trình tự các bước, thời hạn giải quyết, lệ phí, cơ quan thực hiện, căn cứ pháp lý, kiểm tra đối chiếu hồ sơ hiện có và suy luận thủ tục liên quan/cần làm trước.

### Vì sao cần Multi-Agent kết hợp GraphRAG?
| Phương pháp | Hạn chế đối với bài toán hành chính công |
| :--- | :--- |
| **Tra cứu từ khóa** | Không hiểu ngôn ngữ tự nhiên đời thường (VD: hỏi *"làm giấy cho con mới đẻ"* không khớp *"đăng ký khai sinh"*). |
| **Chatbot Rule-based** | Kịch bản cứng nhắc, không thể kết hợp linh hoạt nhiều điều kiện ràng buộc hoặc đối chiếu hồ sơ tự do của người dùng. |
| **RAG truyền thống (Vector)** | Cắt văn bản thành từng đoạn độc lập nên hay đứt gãy mối liên hệ giữa nhiều văn bản/thủ tục (VD: điều kiện ở Nghị định A, giấy tờ thay thế ở Thông tư B, thủ tục liên quan ở lĩnh vực khác). |
| **Multi-Agent + GraphRAG (Giải pháp)** | **GraphRAG** lưu cấu trúc thực thể và quan hệ (Thủ tục – Giấy tờ – Điều kiện – Văn bản pháp lý) giúp suy luận nhiều bước chính xác. **Multi-Agent** chia nhỏ tác vụ phức tạp (tra cứu, đối chiếu hồ sơ, hướng dẫn) cho từng chuyên gia để tăng độ chính xác và dễ kiểm soát lỗi. |

---

## 2. Luồng nghiệp vụ & Kịch bản (PI 1.2)

```mermaid
flowchart TD
    U["Người dùng đặt câu hỏi"] --> R["Bộ điều phối (Router / Supervisor)"]
    R -->|Chào hỏi| G["Phản hồi xã giao & giới thiệu phạm vi"]
    R -->|Ngoài phạm vi Hộ tịch & Cư trú| OOS["Từ chối lịch sự & gợi ý Cổng DVCQG"]
    R -->|Thiếu ngữ cảnh| ASK["Hỏi lại để làm rõ điều kiện/thủ tục"]
    R -->|Tra cứu thủ tục / pháp lý| A1["Agent Tra cứu"]
    R -->|Kiểm tra hồ sơ hiện có| A2["Agent Kiểm tra hồ sơ"]
    R -->|Hỏi các bước, nơi nộp, lệ phí| A3["Agent Hướng dẫn thực hiện"]

    A1 --> T["Gọi Tools (GraphRAG: Vector + Neo4j Cypher)"]
    A2 --> T
    A3 --> T

    T --> C["Kiểm tra điều kiện, ràng buộc & căn cứ pháp lý"]
    C --> S["Tổng hợp câu trả lời có dẫn nguồn rõ ràng"]
    S --> U
    G --> U
    OOS --> U
    ASK --> U
```

### 3 kịch bản nghiệp vụ cốt lõi
1. **Kịch bản 1 – Tra cứu thủ tục & căn cứ pháp lý:** Người dùng hỏi *"Đăng ký thường trú vào nhà bố mẹ đẻ cần điều kiện gì và căn cứ theo luật nào?"* → Bộ điều phối định tuyến sang **Agent Tra cứu** → gọi tìm kiếm ngữ nghĩa + truy vấn đồ thị Neo4j để lấy điều kiện và văn bản căn cứ → trả lời có trích dẫn.
2. **Kịch bản 2 – Kiểm tra thành phần hồ sơ:** Người dùng hỏi *"Tôi muốn đăng ký kết hôn, hiện đã có CCCD và giấy khai sinh bản sao thì còn thiếu gì không?"* → Bộ điều phối định tuyến sang **Agent Kiểm tra hồ sơ** → lấy danh sách giấy tờ bắt buộc (và điều kiện ngoại lệ nếu kết hôn lại/có yếu tố nước ngoài) → đối chiếu với giấy tờ người dùng cung cấp → liệt kê rõ giấy tờ **đã có**, **còn thiếu** (VD: Tờ khai đăng ký kết hôn, Giấy xác nhận tình trạng hôn nhân) và hỏi thêm điều kiện còn thiếu nếu cần.
3. **Kịch bản 3 – Hướng dẫn thực hiện:** Người dùng hỏi *"Hướng dẫn tôi làm thủ tục đăng ký tạm trú ở nhà trọ, nộp ở đâu, mất bao lâu và lệ phí thế nào?"* → Bộ điều phối định tuyến sang **Agent Hướng dẫn** → truy xuất các bước thực hiện, cơ quan tiếp nhận, thời hạn, lệ phí (trực tiếp vs trực tuyến) → trình bày theo từng bước kèm nguồn.

---

## 3. Vai trò các thành phần Multi-Agent (PI 1.3)

| Thành phần | Vai trò chính | Đầu vào | Đầu ra | Giới hạn |
| :--- | :--- | :--- | :--- | :--- |
| **Bộ điều phối (Supervisor / Router)** | Phân loại ý định (intent), kiểm tra phạm vi (Hộ tịch & Cư trú), định tuyến tới đúng Agent, tổng hợp kết quả cuối. | Câu hỏi người dùng + lịch sử hội thoại. | Nhãn định tuyến hoặc câu trả lời cuối cùng có dẫn nguồn. | Không tự bịa nội dung luật; câu ngoài phạm vi phải từ chối ngay. |
| **Agent Tra cứu** | Tìm kiếm thủ tục, phân tích điều kiện áp dụng, suy luận liên kết giữa các thủ tục và trích xuất căn cứ pháp lý. | Yêu cầu tra cứu + ngữ cảnh hội thoại. | Thông tin thủ tục, điều kiện, căn cứ pháp lý và nguồn trích dẫn. | Chỉ kết luận dựa trên kết quả từ Tools (GraphRAG). |
| **Agent Kiểm tra hồ sơ** | Trích xuất danh sách giấy tờ người dùng đang có, đối chiếu với yêu cầu của thủ tục (theo đúng trường hợp cụ thể). | Tên/ngữ cảnh thủ tục + danh sách giấy tờ người dùng nêu. | Bảng đối chiếu: giấy tờ hợp lệ, giấy tờ còn thiếu, lưu ý/điều kiện cần hỏi thêm. | Nếu thủ tục có nhiều nhánh (VD: kết hôn lần đầu vs đã ly hôn) mà user chưa nói rõ → phải hỏi lại. |
| **Agent Hướng dẫn thực hiện** | Trình bày quy trình nộp hồ sơ từng bước, hình thức nộp (trực tiếp/trực tuyến), cơ quan giải quyết, thời hạn và lệ phí. | Thủ tục cần hướng dẫn. | Hướng dẫn từng bước rõ ràng + thời hạn + lệ phí + cơ quan + nguồn. | Không thay thế bước kiểm tra tính hợp lệ của bản cứng giấy tờ thật. |

---

## 4. Kiến trúc hệ thống & Lược đồ Đồ thị tri thức (PI 2.1)

### Kiến trúc tổng thể
```text
Người dùng -> Giao diện Chatbot Web -> FastAPI Service -> Bộ điều phối (LangGraph)
           -> [Agent Tra cứu | Agent Kiểm tra hồ sơ | Agent Hướng dẫn]
           -> Tools (Tool Calling)
           -> GraphRAG (Neo4j Knowledge Graph + Chỉ mục Vector Embedding tiếng Việt)
           -> LLM (Tổng hợp câu trả lời có căn cứ pháp lý & dẫn nguồn)
```

### Lược đồ Đồ thị tri thức (Neo4j Graph Schema)

Gồm **6 loại Nút (Nodes)** đúng yêu cầu PI 2.1:
1. `ThuTuc` *(Thủ tục hành chính)*: `ma_thu_tuc`, `ten`, `linh_vuc`, `muc_do_dvc`, `thoi_han`, `le_phi`, `hinh_thuc_nop`, `mo_ta`, `nguon_url`
2. `GiayTo` *(Giấy tờ / Thành phần hồ sơ)*: `id`, `ten`, `loai` (`bat_buoc` | `co_dieu_kien` | `xuat_trinh`), `mau_don`, `ghi_chu`
3. `DieuKien` *(Điều kiện thực hiện / Trường hợp áp dụng)*: `id`, `mo_ta`, `nhom_truong_hop`
4. `VanBanPhapLy` *(Văn bản pháp lý)*: `so_hieu`, `ten`, `loai_van_ban`, `ngay_ban_hanh`, `trang_thai`, `nguon_url`
5. `CoQuan` *(Cơ quan thực hiện)*: `id`, `ten`, `cap_thuc_hien`
6. `BuocThucHien` *(Bước trong quy trình)*: `id`, `so_thu_tu`, `ten_buoc`, `mo_ta`, `kenh_thuc_hien`

Các **Quan hệ (Relationships)** liên kết giữa các nút:
- `(:ThuTuc)-[:YEU_CAU_GIAY_TO {bat_buoc, so_luong, truong_hop_ap_dung}]->(:GiayTo)`
- `(:ThuTuc)-[:CO_DIEU_KIEN]->(:DieuKien)`
- `(:DieuKien)-[:YEU_CAU_BO_SUNG]->(:GiayTo)` *(rất quan trọng để suy luận nhiều bước: nếu rơi vào điều kiện X thì cần thêm giấy tờ Y)*
- `(:ThuTuc)-[:CAN_CU_PHAP_LY {dieu_khoan}]->(:VanBanPhapLy)`
- `(:GiayTo)-[:QUY_DINH_TAI {dieu_khoan}]->(:VanBanPhapLy)`
- `(:ThuTuc)-[:THUC_HIEN_TAI]->(:CoQuan)`
- `(:ThuTuc)-[:GOM_BUOC {thu_tu}]->(:BuocThucHien)`
- `(:ThuTuc)-[:LIEN_QUAN_DEN {ly_do}]->(:ThuTuc)` *(VD: Đăng ký kết hôn → Cấp Giấy xác nhận tình trạng hôn nhân)*
- `(:ThuTuc)-[:LIEN_THONG_VOI]->(:ThuTuc)` *(VD: Đăng ký khai sinh ↔ Đăng ký thường trú cho trẻ)*
- `(:GiayTo)-[:LA_KET_QUA_CUA]->(:ThuTuc)` *(VD: Giấy xác nhận tình trạng hôn nhân là kết quả của thủ tục Cấp GXN tình trạng hôn nhân)*

---

## 5. Thiết kế 4 Tools & API dịch vụ (PI 2.2)

| STT | Tên Tool | Đầu vào (Parameters) | Đầu ra (Return) | Mục đích |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `semantic_search_procedures` | `query: str`, `linh_vuc: Optional[str]`, `top_k: int = 5` | Danh sách thủ tục & đoạn văn bản liên quan kèm `score` và `nguon_url`. | Tìm kiếm ngữ nghĩa bằng Vector Embedding khi người dùng diễn đạt tự nhiên. |
| 2 | `query_knowledge_graph` | `ma_thu_tuc: Optional[str]`, `ten_thu_tuc: Optional[str]`, `query_type: str` (`full_info` \| `conditions` \| `related_procedures` \| `steps`) | Dữ liệu có cấu trúc từ Neo4j (nút + quan hệ + suy luận nhiều bước). | Truy vấn đồ thị tri thức bằng Cypher để lấy ràng buộc, quan hệ liên thông, điều kiện. |
| 3 | `check_document_completeness` | `ma_thu_tuc: str`, `user_documents: list[str]`, `truong_hop: Optional[str]` | `{da_co: [...], con_thieu: [...], can_xuat_trinh: [...], cau_hoi_lam_ro: [...]}` | Đối chiếu giấy tờ người dùng cung cấp với thành phần hồ sơ yêu cầu từ đồ thị. |
| 4 | `lookup_legal_basis` | `ma_thu_tuc: Optional[str]`, `so_hieu_van_ban: Optional[str]`, `tu_khoa: Optional[str]` | Danh sách `VanBanPhapLy` (`so_hieu`, `ten`, `dieu_khoan`, `nguon_url`) và các thủ tục liên quan. | Tra cứu căn cứ pháp lý và dẫn nguồn chính xác cho mọi câu trả lời. |

### Thiết kế API dịch vụ (FastAPI) & Phân hệ Quản trị Cập nhật Pháp luật
- **Nhóm Chatbot & Tri thức:**
  - `POST /api/chat`: Nhận `{session_id, conversation_id, message, mode}`, chạy LangGraph Multi-Agent (hoặc 3 baseline so sánh), trả về `{answer, intent, agent_used, sources, reasoning_steps, latency_ms}`.
  - `GET /api/procedures`: Liệt kê 49 thủ tục hiện có trong phạm vi hỗ trợ (Hộ tịch, Cư trú & Liên thông).
  - `GET /api/health`: Kiểm tra trạng thái API, thống kê nút/quan hệ Neo4j và chỉ mục Vector Store.
- **Nhóm Xác thực & Lịch sử Hội thoại (SQLite):**
  - `POST /api/auth/google`, `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`: Xác thực Google OAuth 2.0 và tài khoản Email/Mật khẩu (phân quyền Quản trị viên qua `ADMIN_EMAILS`).
  - `GET/POST/DELETE /api/conversations`: Quản lý danh sách và lịch sử hội thoại của từng người dùng.
- **Nhóm Quản trị Tự động Cập nhật Pháp luật & VN Collector Agent (`/admin.php`):**
  - `GET /api/admin/sync/status`, `POST /api/admin/sync/settings`, `POST /api/admin/sync/run`, `GET /api/admin/sync/history`: Cấu hình lịch tự động (UTC+7), chạy đồng bộ thủ công/Dry-run và xem lịch sử cập nhật.
  - `GET/POST /api/admin/procedures/{ma_thu_tuc}`: Chỉnh sửa trực tiếp từng thủ tục bằng tay và đồng bộ tăng dần vào Vector Index + Neo4j.
  - `GET /api/collector/poll`, `POST /api/collector/progress`, `POST /api/collector/submit`, `POST /api/collector/fail`: Giao thức kết nối **VN Collector Agent** (xác thực `X-Collector-Token`, truyền tải gói dữ liệu chuẩn hóa nén Gzip) giúp máy chủ đám mây AWS EC2 đồng bộ xuyên suốt từ IP Việt Nam không bị Geo-blocking.
