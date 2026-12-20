"""
Nạp toàn bộ 49 thủ tục hành chính (Hộ tịch, Cư trú & Liên thông) từ
data/processed/procedures.json vào Đồ thị tri thức Neo4j theo đúng lược đồ 6 loại nút (PI 2.1):
  - ThuTuc, GiayTo, DieuKien, VanBanPhapLy, CoQuan, BuocThucHien
"""

import json
import sys
from pathlib import Path
from neo4j import GraphDatabase

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from src.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE, PROCEDURES_JSON_PATH


CONSTRAINTS_AND_INDEXES = [
    "CREATE CONSTRAINT thu_tuc_ma IF NOT EXISTS FOR (t:ThuTuc) REQUIRE t.ma_thu_tuc IS UNIQUE",
    "CREATE CONSTRAINT giay_to_id IF NOT EXISTS FOR (g:GiayTo) REQUIRE g.id IS UNIQUE",
    "CREATE CONSTRAINT dieu_kien_id IF NOT EXISTS FOR (d:DieuKien) REQUIRE d.id IS UNIQUE",
    "CREATE CONSTRAINT van_ban_so_hieu IF NOT EXISTS FOR (v:VanBanPhapLy) REQUIRE v.so_hieu IS UNIQUE",
    "CREATE CONSTRAINT co_quan_ten IF NOT EXISTS FOR (c:CoQuan) REQUIRE c.ten IS UNIQUE",
    "CREATE CONSTRAINT buoc_id IF NOT EXISTS FOR (b:BuocThucHien) REQUIRE b.id IS UNIQUE",
    "CREATE FULLTEXT INDEX thu_tuc_fulltext IF NOT EXISTS FOR (t:ThuTuc) ON EACH [t.ten, t.linh_vuc, t.ket_qua]",
    "CREATE FULLTEXT INDEX giay_to_fulltext IF NOT EXISTS FOR (g:GiayTo) ON EACH [g.ten, g.truong_hop_ap_dung]",
]


def load_graph(reset: bool = True) -> None:
    procedures = json.loads(PROCEDURES_JSON_PATH.read_text(encoding="utf-8"))
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    with driver.session(database=NEO4J_DATABASE) as session:
        if reset:
            session.run("MATCH (n) DETACH DELETE n")
            print("[OK] Đã xóa dữ liệu đồ thị cũ để nạp mới.")

        for stmt in CONSTRAINTS_AND_INDEXES:
            session.run(stmt)
        print("[OK] Đã tạo constraints và fulltext indexes cho 6 loại nút.")

        # 1. Nạp nút ThuTuc và các nút trực thuộc
        for p in procedures:
            ma = p["ma_thu_tuc"]
            ket_qua_str = "; ".join(r["ten"] for r in p.get("ket_qua_giai_quyet", []))
            hinh_thuc_str = ", ".join(p.get("hinh_thuc_nop", []))
            doi_tuong_str = ", ".join(p.get("doi_tuong_thuc_hien", []))

            session.run(
                """
                MERGE (t:ThuTuc {ma_thu_tuc: $ma})
                SET t.ten = $ten,
                    t.linh_vuc = $linh_vuc,
                    t.so_quyet_dinh = $so_qd,
                    t.co_quan_ban_hanh = $cq_bh,
                    t.hinh_thuc_nop = $hinh_thuc,
                    t.doi_tuong = $doi_tuong,
                    t.thoi_han = $thoi_han,
                    t.le_phi = $le_phi,
                    t.ket_qua = $ket_qua,
                    t.nguon_url = $url,
                    t.ngay_thu_thap = $ngay
                """,
                ma=ma,
                ten=p["ten_thu_tuc"],
                linh_vuc=p["linh_vuc"],
                so_qd=p.get("so_quyet_dinh", ""),
                cq_bh=p.get("co_quan_ban_hanh", ""),
                hinh_thuc=hinh_thuc_str,
                doi_tuong=doi_tuong_str,
                thoi_han=p.get("thoi_han_giai_quyet", ""),
                le_phi=p.get("le_phi", ""),
                ket_qua=ket_qua_str,
                url=p["nguon_du_lieu"]["url"],
                ngay=p["nguon_du_lieu"]["ngay_thu_thap"],
            )

            # Cơ quan thực hiện
            for cq in p.get("co_quan_thuc_hien", []):
                session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                    MERGE (c:CoQuan {ten: $ten})
                    SET c.cap_thuc_hien = $cap
                    MERGE (t)-[:THUC_HIEN_TAI]->(c)
                    """,
                    ma=ma,
                    ten=cq["ten"],
                    cap=cq.get("cap_thuc_hien", ""),
                )

            # Văn bản pháp lý
            for vb in p.get("can_cu_phap_ly", []):
                session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                    MERGE (v:VanBanPhapLy {so_hieu: $so_hieu})
                    SET v.ten = $ten
                    MERGE (t)-[:CAN_CU_PHAP_LY]->(v)
                    """,
                    ma=ma,
                    so_hieu=vb["so_hieu"],
                    ten=vb["ten"],
                )

            # Bước thực hiện
            for buoc in p.get("trinh_tu_thuc_hien", []):
                buoc_id = f"{ma}_B{buoc['so_thu_tu']}"
                session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                    MERGE (b:BuocThucHien {id: $bid})
                    SET b.so_thu_tu = $stt,
                        b.nhom_truong_hop = $nhom,
                        b.ten_buoc = $ten_buoc,
                        b.mo_ta = $mo_ta
                    MERGE (t)-[:GOM_BUOC {thu_tu: $stt}]->(b)
                    """,
                    ma=ma,
                    bid=buoc_id,
                    stt=buoc["so_thu_tu"],
                    nhom=buoc.get("nhom_truong_hop", "Chung"),
                    ten_buoc=buoc["ten_buoc"],
                    mo_ta=buoc["mo_ta"],
                )

            # Điều kiện chung từ API
            for dk in p.get("dieu_kien", []):
                session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                    MERGE (d:DieuKien {id: $did})
                    SET d.nhom_truong_hop = $nhom,
                        d.mo_ta = $mo_ta,
                        d.loai = 'dieu_kien_chung'
                    MERGE (t)-[:CO_DIEU_KIEN]->(d)
                    """,
                    ma=ma,
                    did=dk["id"],
                    nhom=dk["nhom_truong_hop"],
                    mo_ta=dk["mo_ta"],
                )

            # Điều kiện theo nhóm trường hợp hồ sơ (executionCases)
            case_id_by_name = {}
            for cg in p.get("truong_hop_ho_so", []):
                cname = cg["ten_truong_hop"]
                cid = cg["id"]
                case_id_by_name[cname] = cid
                if cname.lower() not in ("hồ sơ chung", "* giấy tờ phải nộp:", "* giấy tờ phải xuất trình:"):
                    session.run(
                        """
                        MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                        MERGE (d:DieuKien {id: $cid})
                        SET d.nhom_truong_hop = $cname,
                            d.mo_ta = $cname,
                            d.loai = 'truong_hop_ho_so'
                        MERGE (t)-[:CO_DIEU_KIEN]->(d)
                        """,
                        ma=ma,
                        cid=cid,
                        cname=cname,
                    )

            # Giấy tờ / Thành phần hồ sơ
            for idx, gt in enumerate(p.get("thanh_phan_ho_so", []), start=1):
                # Gắn mã thủ tục vào id để đảm bảo duy nhất theo từng thủ tục/trường hợp
                gid = f"{ma}_GT_{idx}"
                cname = gt.get("truong_hop_ap_dung", "Hồ sơ chung")
                session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                    MERGE (g:GiayTo {id: $gid})
                    SET g.ma_giay_to = $ma_gt,
                        g.ten = $ten,
                        g.loai = $loai,
                        g.bat_buoc = $bat_buoc,
                        g.ban_chinh = $ban_chinh,
                        g.ban_sao = $ban_sao,
                        g.truong_hop_ap_dung = $truong_hop,
                        g.la_ket_qua_cua_thu_tuc = $src_proc
                    MERGE (t)-[:YEU_CAU_GIAY_TO {
                        loai: $loai,
                        bat_buoc: $bat_buoc,
                        ban_chinh: $ban_chinh,
                        ban_sao: $ban_sao,
                        truong_hop_ap_dung: $truong_hop
                    }]->(g)
                    """,
                    ma=ma,
                    gid=gid,
                    ma_gt=gt.get("ma_giay_to", ""),
                    ten=gt["ten"],
                    loai=gt["loai"],
                    bat_buoc=gt["bat_buoc"],
                    ban_chinh=gt["ban_chinh"],
                    ban_sao=gt["ban_sao"],
                    truong_hop=cname,
                    src_proc=gt.get("la_ket_qua_cua_thu_tuc") or "",
                )

                # Nối DieuKien -> YEU_CAU_BO_SUNG -> GiayTo nếu thuộc trường hợp điều kiện cụ thể
                cid = case_id_by_name.get(cname)
                if cid and cname.lower() not in ("hồ sơ chung", "* giấy tờ phải nộp:", "* giấy tờ phải xuất trình:"):
                    session.run(
                        """
                        MATCH (d:DieuKien {id: $cid})
                        MATCH (g:GiayTo {id: $gid})
                        MERGE (d)-[:YEU_CAU_BO_SUNG]->(g)
                        """,
                        cid=cid,
                        gid=gid,
                    )

        # 2. Tạo các quan hệ liên kết chéo giữa các thủ tục & GiayTo -> LA_KET_QUA_CUA -> ThuTuc
        for p in procedures:
            ma = p["ma_thu_tuc"]
            for link in p.get("thu_tuc_lien_quan", []):
                rel = link["loai_quan_he"]
                dst = link["ma_thu_tuc_dich"]
                ly_do = link["ly_do"]
                if rel == "LIEN_THONG_VOI":
                    session.run(
                        """
                        MATCH (a:ThuTuc {ma_thu_tuc: $src})
                        MATCH (b:ThuTuc {ma_thu_tuc: $dst})
                        MERGE (a)-[r:LIEN_THONG_VOI]->(b)
                        SET r.ly_do = $ly_do
                        """,
                        src=ma,
                        dst=dst,
                        ly_do=ly_do,
                    )
                else:
                    session.run(
                        """
                        MATCH (a:ThuTuc {ma_thu_tuc: $src})
                        MATCH (b:ThuTuc {ma_thu_tuc: $dst})
                        MERGE (a)-[r:LIEN_QUAN_DEN]->(b)
                        SET r.ly_do = $ly_do
                        """,
                        src=ma,
                        dst=dst,
                        ly_do=ly_do,
                    )

        # Nối GiayTo -> LA_KET_QUA_CUA -> ThuTuc
        session.run(
            """
            MATCH (g:GiayTo)
            WHERE g.la_ket_qua_cua_thu_tuc <> ''
            MATCH (t:ThuTuc {ma_thu_tuc: g.la_ket_qua_cua_thu_tuc})
            MERGE (g)-[:LA_KET_QUA_CUA]->(t)
            """
        )

        # 3. Thống kê đồ thị sau khi nạp
        node_stats = session.run(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS cnt ORDER BY cnt DESC"
        ).data()
        rel_stats = session.run(
            "MATCH ()-[r]->() RETURN type(r) AS rel, count(*) AS cnt ORDER BY cnt DESC"
        ).data()

        print("\n=== THỐNG KÊ ĐỒ THỊ TRI THỨC NEO4J ===")
        print("Các loại Nút (Nodes):")
        for row in node_stats:
            print(f"  - {row['label']}: {row['cnt']}")
        print("Các loại Quan hệ (Relationships):")
        for row in rel_stats:
            print(f"  - {row['rel']}: {row['cnt']}")

    driver.close()


if __name__ == "__main__":
    load_graph(reset=True)
