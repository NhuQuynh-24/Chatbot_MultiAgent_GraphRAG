"""
Client truy vấn Đồ thị tri thức Neo4j bằng Cypher (PI 2.2, PI 3.1, PI 3.2, PI 3.4).
Cung cấp các truy vấn có cấu trúc 1-hop và suy luận nhiều bước (2-hop) qua 6 loại nút:
  ThuTuc, GiayTo, DieuKien, VanBanPhapLy, CoQuan, BuocThucHien.
"""

from functools import lru_cache
import re
from neo4j import GraphDatabase

from src.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE


class Neo4jKnowledgeGraph:
    def __init__(
        self,
        uri: str = NEO4J_URI,
        user: str = NEO4J_USER,
        password: str = NEO4J_PASSWORD,
        database: str = NEO4J_DATABASE,
    ) -> None:
        self.database = database
        self.driver = GraphDatabase.driver(
            uri,
            auth=(user, password),
            notifications_min_severity="OFF",
        )

    def close(self) -> None:
        self.driver.close()

    def health_check(self) -> dict:
        with self.driver.session(database=self.database) as session:
            nodes = session.run(
                "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS cnt"
            ).data()
            rels = session.run(
                "MATCH ()-[r]->() RETURN type(r) AS rel, count(*) AS cnt"
            ).data()
        return {
            "status": "ok",
            "nodes": {r["label"]: r["cnt"] for r in nodes},
            "relationships": {r["rel"]: r["cnt"] for r in rels},
        }

    def list_procedures(self) -> list[dict]:
        with self.driver.session(database=self.database) as session:
            return session.run(
                """
                MATCH (t:ThuTuc)
                OPTIONAL MATCH (t)-[:THUC_HIEN_TAI]->(c:CoQuan)
                RETURN t.ma_thu_tuc AS ma_thu_tuc,
                       t.ten AS ten_thu_tuc,
                       t.linh_vuc AS linh_vuc,
                       collect(DISTINCT c.ten) AS co_quan_thuc_hien,
                       t.nguon_url AS url
                ORDER BY t.linh_vuc, t.ma_thu_tuc
                """
            ).data()

    def search_fulltext(self, query: str, limit: int = 5) -> list[dict]:
        """Tìm ứng viên thủ tục bằng Neo4j Fulltext Index (lọc stopword tiếng Việt để tránh nhiễu)."""
        stopwords = {
            "tôi", "muốn", "cần", "làm", "thủ", "tục", "gì", "nào", "như", "thế", "nào",
            "có", "phải", "không", "và", "của", "cho", "với", "tại", "khi", "được", "để",
            "bao", "nhiêu", "lâu", "mấy", "ngày", "ở", "đâu", "hộ", "cách", "các", "bước",
            "hướng", "dẫn", "giấy", "tờ", "hồ", "sơ", "thì", "về", "trong", "đã", "chưa",
        }
        cleaned = re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', " ", query).strip()
        if not cleaned:
            return []
        terms = [t for t in cleaned.split() if len(t) >= 2 and t.lower() not in stopwords][:10]
        if not terms:
            return []
        lucene_query = " OR ".join(terms)

        with self.driver.session(database=self.database) as session:
            rows = session.run(
                """
                CALL db.index.fulltext.queryNodes('thu_tuc_fulltext', $q) YIELD node, score
                RETURN node.ma_thu_tuc AS ma_thu_tuc,
                       node.ten AS ten_thu_tuc,
                       node.linh_vuc AS linh_vuc,
                       node.nguon_url AS url,
                       score
                LIMIT $limit
                """,
                q=lucene_query,
                limit=limit,
            ).data()
        return rows

    def get_procedure_subgraph(self, ma_thu_tuc: str) -> dict | None:
        """
        Truy vấn 1-hop toàn bộ thông tin có cấu trúc của một thủ tục từ Neo4j:
        ThuTuc + CoQuan + VanBanPhapLy + DieuKien + GiayTo (kèm trường hợp) + BuocThucHien.
        """
        with self.driver.session(database=self.database) as session:
            proc_row = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})
                OPTIONAL MATCH (t)-[:THUC_HIEN_TAI]->(c:CoQuan)
                OPTIONAL MATCH (t)-[:CAN_CU_PHAP_LY]->(v:VanBanPhapLy)
                RETURN t.ma_thu_tuc AS ma_thu_tuc,
                       t.ten AS ten_thu_tuc,
                       t.linh_vuc AS linh_vuc,
                       t.hinh_thuc_nop AS hinh_thuc_nop,
                       t.doi_tuong AS doi_tuong,
                       t.thoi_han AS thoi_han,
                       t.le_phi AS le_phi,
                       t.ket_qua AS ket_qua,
                       t.nguon_url AS url,
                       collect(DISTINCT c.ten) AS co_quan_thuc_hien,
                       collect(DISTINCT {so_hieu: v.so_hieu, ten: v.ten}) AS can_cu_phap_ly
                """,
                ma=ma_thu_tuc,
            ).single()

            if not proc_row:
                return None

            docs = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[r:YEU_CAU_GIAY_TO]->(g:GiayTo)
                OPTIONAL MATCH (g)-[:LA_KET_QUA_CUA]->(src_t:ThuTuc)
                RETURN g.id AS id,
                       g.ten AS ten,
                       r.loai AS loai,
                       r.bat_buoc AS bat_buoc,
                       r.ban_chinh AS ban_chinh,
                       r.ban_sao AS ban_sao,
                       r.truong_hop_ap_dung AS truong_hop_ap_dung,
                       src_t.ma_thu_tuc AS la_ket_qua_cua_ma,
                       src_t.ten AS la_ket_qua_cua_ten
                ORDER BY g.id
                """,
                ma=ma_thu_tuc,
            ).data()

            conditions = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[:CO_DIEU_KIEN]->(d:DieuKien)
                OPTIONAL MATCH (d)-[:YEU_CAU_BO_SUNG]->(g:GiayTo)
                RETURN d.id AS id,
                       d.loai AS loai,
                       d.nhom_truong_hop AS nhom_truong_hop,
                       d.mo_ta AS mo_ta,
                       collect(DISTINCT g.ten) AS giay_to_bo_sung
                ORDER BY d.id
                """,
                ma=ma_thu_tuc,
            ).data()

            steps = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[r:GOM_BUOC]->(b:BuocThucHien)
                RETURN b.so_thu_tu AS so_thu_tu,
                       b.nhom_truong_hop AS nhom_truong_hop,
                       b.ten_buoc AS ten_buoc,
                       b.mo_ta AS mo_ta
                ORDER BY r.thu_tu
                """,
                ma=ma_thu_tuc,
            ).data()

        result = dict(proc_row)
        result["can_cu_phap_ly"] = [
            vb for vb in result["can_cu_phap_ly"] if vb.get("so_hieu")
        ]
        result["thanh_phan_ho_so"] = docs
        result["dieu_kien"] = conditions
        result["trinh_tu_thuc_hien"] = steps
        return result

    def get_multi_hop_related(self, ma_thu_tuc: str) -> dict:
        """
        Truy vấn suy luận nhiều bước (2-hop) từ một thủ tục hạt giống:
          1. Thủ tục liên thông / liên quan trực tiếp (cả 2 chiều) kèm cơ quan, thời hạn, lệ phí, căn cứ pháp lý.
          2. Giấy tờ yêu cầu là KẾT QUẢ CỦA một thủ tục khác (ThuTuc -> GiayTo -> LA_KET_QUA_CUA -> ThuTuc2).
        """
        with self.driver.session(database=self.database) as session:
            related_procs = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[r:LIEN_QUAN_DEN|LIEN_THONG_VOI]-(other:ThuTuc)
                OPTIONAL MATCH (other)-[:THUC_HIEN_TAI]->(c:CoQuan)
                OPTIONAL MATCH (other)-[:CAN_CU_PHAP_LY]->(v:VanBanPhapLy)
                RETURN type(r) AS loai_quan_he,
                       r.ly_do AS ly_do,
                       other.ma_thu_tuc AS ma_thu_tuc,
                       other.ten AS ten_thu_tuc,
                       other.linh_vuc AS linh_vuc,
                       other.thoi_han AS thoi_han,
                       other.le_phi AS le_phi,
                       other.nguon_url AS url,
                       collect(DISTINCT c.ten) AS co_quan_thuc_hien,
                       collect(DISTINCT v.so_hieu)[..6] AS can_cu_phap_ly
                """,
                ma=ma_thu_tuc,
            ).data()

            prerequisite_docs = session.run(
                """
                MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[:YEU_CAU_GIAY_TO]->(g:GiayTo)-[:LA_KET_QUA_CUA]->(pre:ThuTuc)
                OPTIONAL MATCH (pre)-[:THUC_HIEN_TAI]->(c:CoQuan)
                OPTIONAL MATCH (pre)-[:CAN_CU_PHAP_LY]->(v:VanBanPhapLy)
                RETURN DISTINCT g.ten AS giay_to_yeu_cau,
                       pre.ma_thu_tuc AS ma_thu_tuc_truoc,
                       pre.ten AS ten_thu_tuc_truoc,
                       pre.thoi_han AS thoi_han,
                       pre.le_phi AS le_phi,
                       pre.nguon_url AS url,
                       collect(DISTINCT c.ten) AS co_quan_thuc_hien,
                       collect(DISTINCT v.so_hieu)[..5] AS can_cu_phap_ly
                """,
                ma=ma_thu_tuc,
            ).data()

        return {
            "ma_thu_tuc_goc": ma_thu_tuc,
            "thu_tuc_lien_quan_va_lien_thong": related_procs,
            "giay_to_can_lam_thu_tuc_truoc": prerequisite_docs,
        }

    def lookup_legal_basis(
        self,
        ma_thu_tuc: str | None = None,
        so_hieu: str | None = None,
        keyword: str | None = None,
    ) -> list[dict]:
        """Tra cứu văn bản pháp lý và các thủ tục áp dụng (dùng cho Tool 4 ở Tuần 6)."""
        with self.driver.session(database=self.database) as session:
            if ma_thu_tuc:
                return session.run(
                    """
                    MATCH (t:ThuTuc {ma_thu_tuc: $ma})-[:CAN_CU_PHAP_LY]->(v:VanBanPhapLy)
                    RETURN v.so_hieu AS so_hieu,
                           v.ten AS ten_van_ban,
                           collect(DISTINCT {ma: t.ma_thu_tuc, ten: t.ten, url: t.nguon_url}) AS thu_tuc_ap_dung
                    ORDER BY v.so_hieu
                    """,
                    ma=ma_thu_tuc,
                ).data()

            term = (so_hieu or keyword or "").strip().lower()
            if not term:
                return session.run(
                    """
                    MATCH (v:VanBanPhapLy)<-[:CAN_CU_PHAP_LY]-(t:ThuTuc)
                    RETURN v.so_hieu AS so_hieu,
                           v.ten AS ten_van_ban,
                           count(DISTINCT t) AS so_thu_tuc_ap_dung
                    ORDER BY so_thu_tuc_ap_dung DESC
                    LIMIT 15
                    """
                ).data()

            return session.run(
                """
                MATCH (v:VanBanPhapLy)<-[:CAN_CU_PHAP_LY]-(t:ThuTuc)
                WHERE toLower(v.so_hieu) CONTAINS $term OR toLower(v.ten) CONTAINS $term
                RETURN v.so_hieu AS so_hieu,
                       v.ten AS ten_van_ban,
                       collect(DISTINCT {ma: t.ma_thu_tuc, ten: t.ten, url: t.nguon_url}) AS thu_tuc_ap_dung
                ORDER BY v.so_hieu
                LIMIT 10
                """,
                term=term,
            ).data()


@lru_cache(maxsize=1)
def get_neo4j_graph() -> Neo4jKnowledgeGraph:
    return Neo4jKnowledgeGraph()
