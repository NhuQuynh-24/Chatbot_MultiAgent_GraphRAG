"""
Chỉ mục tìm kiếm Vector + Hybrid BM25 Reranking cho 49 thủ tục Hộ tịch & Cư trú (PI 3.2).
Hỗ trợ 2 chế độ để so sánh thực nghiệm ở Tuần 8:
  1. search_vector_only   : Chỉ Cosine Similarity (dùng cho Baseline RAG truyền thống)
  2. search_hybrid_rerank : Kết hợp Dense Vector + Sparse BM25 bằng RRF + Title/Code Boost
"""

import json
import re
from functools import lru_cache
from pathlib import Path
import numpy as np
from rank_bm25 import BM25Okapi

from src.config import VECTOR_INDEX_DIR
from src.llm import embed_query


def _tokenize_vi(text: str) -> list[str]:
    text = text.lower()
    # Giữ mã thủ tục dạng 1.001193 và các từ tiếng Việt có dấu
    tokens = re.findall(r"\d+\.\d+|[a-z0-9àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]+", text)
    return tokens


class HybridVectorStore:
    def __init__(self, index_dir: Path = VECTOR_INDEX_DIR) -> None:
        chunks_path = index_dir / "chunks.json"
        emb_path = index_dir / "embeddings.npy"
        if not chunks_path.exists() or not emb_path.exists():
            raise FileNotFoundError(
                f"Chưa tìm thấy Vector Index tại {index_dir}. Hãy chạy src/ingestion/build_vector_index.py trước."
            )

        self.chunks: list[dict] = json.loads(chunks_path.read_text(encoding="utf-8"))
        self.embeddings: np.ndarray = np.load(emb_path).astype(np.float32)

        # Xây dựng chỉ mục BM25 song song để hỗ trợ Hybrid Search + Reranking
        corpus_tokens = [_tokenize_vi(c["text"]) for c in self.chunks]
        self.bm25 = BM25Okapi(corpus_tokens)

    def _filter_indices(self, linh_vuc: str | None) -> list[int]:
        if not linh_vuc:
            return list(range(len(self.chunks)))
        target = linh_vuc.strip().lower()
        matched = [
            i for i, c in enumerate(self.chunks)
            if target in c.get("linh_vuc", "").lower()
        ]
        return matched if matched else list(range(len(self.chunks)))

    def search_vector_only(
        self,
        query: str,
        top_k: int = 5,
        linh_vuc: str | None = None,
    ) -> list[dict]:
        """Tìm kiếm thuần Vector Cosine Similarity (Baseline RAG truyền thống)."""
        q_vec = embed_query(query)
        scores = self.embeddings @ q_vec  # Đã chuẩn hóa L2 nên tích vô hướng = Cosine

        valid_idx = self._filter_indices(linh_vuc)
        ranked = sorted(valid_idx, key=lambda i: float(scores[i]), reverse=True)[:top_k]

        results = []
        for rank, idx in enumerate(ranked, start=1):
            item = dict(self.chunks[idx])
            item["vector_score"] = round(float(scores[idx]), 4)
            item["score"] = item["vector_score"]
            item["rank"] = rank
            results.append(item)
        return results

    def search_hybrid_rerank(
        self,
        query: str,
        top_k: int = 6,
        linh_vuc: str | None = None,
        vector_weight: float = 0.65,
        bm25_weight: float = 0.35,
        rrf_k: int = 40,
    ) -> list[dict]:
        """
        Truy xuất tinh chỉnh (PI 3.2):
        Kết hợp Dense Vector (ngữ nghĩa) + Sparse BM25 (từ khóa chính xác) bằng Reciprocal Rank Fusion (RRF),
        kèm điểm thưởng khớp mã thủ tục / tiêu đề và giữ lại vector_score để lọc ngoài phạm vi.
        """
        q_vec = embed_query(query)
        vec_scores = self.embeddings @ q_vec

        q_tokens = _tokenize_vi(query)
        bm25_scores = self.bm25.get_scores(q_tokens) if q_tokens else np.zeros(len(self.chunks))

        valid_idx = self._filter_indices(linh_vuc)
        vec_order = sorted(valid_idx, key=lambda i: float(vec_scores[i]), reverse=True)
        bm25_order = sorted(valid_idx, key=lambda i: float(bm25_scores[i]), reverse=True)

        vec_rank = {idx: r for r, idx in enumerate(vec_order, start=1)}
        bm25_rank = {idx: r for r, idx in enumerate(bm25_order, start=1)}

        query_low = query.lower()
        code_matches = set(re.findall(r"\b\d\.\d{6}\b", query_low))

        # Ánh xạ nghiệp vụ đặc thù năm 2026 (các thủ tục đã hợp nhất theo TT 116/2026/TT-BCA & từ đồng nghĩa đời thường)
        alias_targets: set[str] = set()
        if any(k in query_low for k in ("tách hộ", "xóa đăng ký thường trú", "xóa thường trú", "điều chỉnh thông tin về cư trú", "điều chỉnh thông tin cư trú")):
            alias_targets.add("1.116788")
        if any(k in query_low for k in ("gia hạn tạm trú", "xóa đăng ký tạm trú", "xóa tạm trú")):
            alias_targets.add("1.116789")
        if any(k in query_low for k in ("đổi tên", "thay đổi tên", "thay đổi họ", "sửa ngày sinh", "sửa lỗi sai", "cải chính")):
            alias_targets.add("1.004859")

        scored_indices = []
        for idx in valid_idx:
            rrf = (
                vector_weight / (rrf_k + vec_rank[idx])
                + bm25_weight / (rrf_k + bm25_rank[idx])
            )
            c = self.chunks[idx]
            boost = 0.0
            # Thưởng mạnh nếu người dùng nêu trực tiếp mã thủ tục
            if code_matches and c["ma_thu_tuc"] in code_matches:
                boost += 0.05
            # Thưởng khớp nghiệp vụ hợp nhất / đồng nghĩa đời thường
            if alias_targets and c["ma_thu_tuc"] in alias_targets:
                boost += 0.025
            # Thưởng nhẹ nếu tên thủ tục có nhiều từ trùng câu hỏi
            title_tokens = set(_tokenize_vi(c["ten_thu_tuc"]))
            q_set = set(q_tokens)
            if title_tokens and q_set:
                overlap = len(title_tokens & q_set) / max(len(title_tokens), 1)
                boost += 0.012 * overlap

            # Thưởng nhẹ cho loại chunk phù hợp ý định trong câu hỏi
            ctype = c.get("chunk_type", "")
            if any(w in query_low for w in ("hồ sơ", "giấy tờ", "thiếu", "cần mang")) and ctype == "documents":
                boost += 0.004
            elif any(w in query_low for w in ("bước", "quy trình", "trình tự", "nộp ở đâu", "cách làm")) and ctype == "steps":
                boost += 0.004
            elif any(w in query_low for w in ("lệ phí", "thời hạn", "bao lâu", "cơ quan", "căn cứ")) and ctype == "overview":
                boost += 0.004

            total_score = rrf + boost
            scored_indices.append((idx, total_score))

        scored_indices.sort(key=lambda x: x[1], reverse=True)
        top_items = scored_indices[:top_k]

        results = []
        for rank, (idx, total_score) in enumerate(top_items, start=1):
            item = dict(self.chunks[idx])
            item["vector_score"] = round(float(vec_scores[idx]), 4)
            item["bm25_score"] = round(float(bm25_scores[idx]), 4)
            item["score"] = round(float(total_score), 5)
            item["rank"] = rank
            results.append(item)
        return results


@lru_cache(maxsize=1)
def get_vector_store() -> HybridVectorStore:
    return HybridVectorStore()
