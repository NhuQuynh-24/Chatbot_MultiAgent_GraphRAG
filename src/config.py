"""Cấu hình trung tâm cho hệ thống Chatbot Multi-Agent + GraphRAG."""

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

# Đường dẫn dữ liệu
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
PROCEDURES_JSON_PATH = PROCESSED_DIR / "procedures.json"
LEGAL_DOCS_JSON_PATH = PROCESSED_DIR / "legal_documents.json"
VECTOR_INDEX_DIR = PROCESSED_DIR / "vector_index"

# Cấu hình Neo4j (hỗ trợ cả Docker cục bộ và Neo4j AuraDB Cloud)
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER") or os.getenv("NEO4J_USERNAME") or "neo4j"
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password123")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE") or "neo4j"

# Cấu hình Gemini API
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")

# Cấu hình Google Sign-In & SQLite lưu lịch sử chat
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
AUTH_SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "tthc-multiagent-graphrag-secret-2026")
CHAT_DB_PATH = Path(os.getenv("CHAT_DB_PATH", str(DATA_DIR / "chat_history.db")))

# Danh sách email Quản trị viên (phân tách bằng dấu phẩy trong .env)
_DEFAULT_ADMIN_EMAILS = "quynhnong342@gmail.com,dtc235200638@ictu.edu.vn"
ADMIN_EMAILS: set[str] = {
    e.strip().lower()
    for e in os.getenv("ADMIN_EMAILS", _DEFAULT_ADMIN_EMAILS).split(",")
    if e.strip()
}


def is_admin_email(email: str | None) -> bool:
    return bool(email and email.strip().lower() in ADMIN_EMAILS)
