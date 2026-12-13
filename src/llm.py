"""
Wrapper gọi Gemini API (SDK mới google-genai >= 3.5.0) cho cả LLM và Embedding.
- Sử dụng Interactions API (`client.interactions.create`) với model hiện hành:
  ưu tiên `gemini-4-hydrogen`, tự động fallback sang `gemini-3.5-flash-lite` / `gemini-4-argon`
  khi gặp lỗi 503 quá tải hoặc 429 giới hạn tốc độ.
- Sử dụng `gemini-embedding-001` có cache bộ nhớ để tiết kiệm quota truy vấn lặp.
"""

import time
from functools import lru_cache
import numpy as np
from google import genai

from src.config import GOOGLE_API_KEY, GEMINI_MODEL, GEMINI_EMBEDDING_MODEL

FALLBACK_MODELS = [
    GEMINI_MODEL,
    "gemini-3.5-flash-lite",
    "gemini-4-argon",
    "gemini-4-hydrogen",
]


@lru_cache(maxsize=1)
def get_genai_client() -> genai.Client:
    if not GOOGLE_API_KEY:
        raise RuntimeError("Thiếu GOOGLE_API_KEY trong file .env")
    return genai.Client(api_key=GOOGLE_API_KEY)


def _dedup_models(primary: str | None = None) -> list[str]:
    ordered = ([primary] if primary else []) + FALLBACK_MODELS
    seen = set()
    result = []
    for m in ordered:
        if m and m not in seen:
            seen.add(m)
            result.append(m)
    return result


def generate_text(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.1,
    model: str | None = None,
) -> tuple[str, str]:
    """
    Sinh văn bản bằng Gemini Interactions API (có retry & fallback model).
    Trả về: (output_text, model_used)
    """
    client = get_genai_client()
    candidates = _dedup_models(model)
    last_error: Exception | None = None

    for candidate in candidates:
        for attempt in range(1, 3):
            try:
                kwargs = {
                    "model": candidate,
                    "input": prompt,
                    "store": False,
                    "timeout": 25.0,
                    "generation_config": {"temperature": temperature},
                }
                if system_instruction:
                    kwargs["system_instruction"] = system_instruction

                interaction = client.interactions.create(**kwargs)
                text = (interaction.output_text or "").strip()
                return text, candidate
            except Exception as exc:
                last_error = exc
                msg = str(exc)
                if "503" in msg or "service_unavailable" in msg.lower() or "timed out" in msg.lower() or "timeout" in msg.lower():
                    # Model đang quá tải hoặc phản hồi chậm -> chuyển ngay sang model fallback tiếp theo
                    break
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    time.sleep(3 * attempt)
                    continue
                raise

    raise RuntimeError(f"Không thể gọi Gemini API sau khi thử {candidates}: {last_error}")


@lru_cache(maxsize=512)
def _embed_query_cached(text: str) -> tuple[float, ...]:
    client = get_genai_client()
    cleaned = text.strip()[:2000]
    for attempt in range(1, 5):
        try:
            resp = client.models.embed_content(
                model=GEMINI_EMBEDDING_MODEL,
                contents=cleaned,
            )
            vec = np.array(resp.embeddings[0].values, dtype=np.float32)
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            return tuple(vec.tolist())
        except Exception as exc:
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg:
                time.sleep(5 * attempt)
                continue
            raise
    raise RuntimeError("Lỗi gọi Gemini Embedding API sau nhiều lần thử.")


def embed_query(text: str) -> np.ndarray:
    """Trả về vector embedding đã chuẩn hóa L2 cho câu hỏi người dùng."""
    return np.array(_embed_query_cached(text), dtype=np.float32)
