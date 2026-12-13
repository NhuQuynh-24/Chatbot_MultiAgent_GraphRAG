// =========================================================================
// CÁC CÂU TRUY VẤN CYPHER MẪU CHO ĐỒ THỊ TRI THỨC HỘ TỊCH & CƯ TRÚ (PI 2.1, PI 3.4)
// Mở Neo4j Browser tại: http://localhost:7474 (user: neo4j / pass: password123)
// =========================================================================

// 1. Xem tổng quan mạng lưới liên kết giữa các Thủ tục Hộ tịch & Cư trú (chụp ảnh đưa vào báo cáo!)
MATCH (a:ThuTuc)-[r:LIEN_QUAN_DEN|LIEN_THONG_VOI]->(b:ThuTuc)
RETURN a, r, b;

// 2. Xem đầy đủ cấu trúc 1 thủ tục: Đăng ký khai sinh (1.001193)
MATCH (t:ThuTuc {ma_thu_tuc: "1.001193"})-[r]-(n)
RETURN t, r, n
LIMIT 50;

// 3. Suy luận nhiều bước (Multi-hop 1): Muốn Đăng ký kết hôn cần giấy tờ gì là kết quả của thủ tục khác?
MATCH (t1:ThuTuc {ma_thu_tuc: "1.000894"})-[:YEU_CAU_GIAY_TO]->(g:GiayTo)-[:LA_KET_QUA_CUA]->(t2:ThuTuc)
RETURN t1.ten AS ThuTucChinh, g.ten AS GiayToCanCo, t2.ma_thu_tuc AS MaThuTucTruoc, t2.ten AS ThuTucCanLamTruoc;

// 4. Suy luận nhiều bước (Multi-hop 2): Đăng ký thường trú vào nhà thuê/mượn/ở nhờ cần điều kiện và giấy tờ bổ sung gì?
MATCH (t:ThuTuc {ma_thu_tuc: "1.116788"})-[:CO_DIEU_KIEN]->(d:DieuKien)-[:YEU_CAU_BO_SUNG]->(g:GiayTo)
WHERE toLower(d.mo_ta) CONTAINS "thuê"
RETURN t.ten AS ThuTuc, d.mo_ta AS TruongHop, collect(g.ten) AS DanhSachGiayTo;

// 5. Suy luận nhiều bước (Multi-hop 3): Liên thông khai sinh - thường trú - BHYT liên kết những thủ tục và văn bản pháp lý nào?
MATCH (t:ThuTuc {ma_thu_tuc: "3.000722"})-[:LIEN_THONG_VOI]->(sub:ThuTuc)-[:CAN_CU_PHAP_LY]->(vb:VanBanPhapLy)
RETURN t.ten AS ThuTucLienThong, sub.ten AS ThuTucThanhPhan, collect(DISTINCT vb.so_hieu) AS CanCuPhapLy;

// 6. Tra cứu các thủ tục cùng chịu sự điều chỉnh của Thông tư 116/2026/TT-BCA
MATCH (t:ThuTuc)-[:CAN_CU_PHAP_LY]->(vb:VanBanPhapLy)
WHERE vb.so_hieu CONTAINS "116/2026"
RETURN vb.so_hieu AS VanBan, t.ma_thu_tuc AS MaThuTuc, t.ten AS TenThuTuc;
