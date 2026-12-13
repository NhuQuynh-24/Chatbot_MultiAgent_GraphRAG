"""
CSDL SQLite lưu tài khoản người dùng (Google OAuth 2.0 & Email/Mật khẩu băm PBKDF2-SHA256)
và lịch sử các cuộc trò chuyện cũ bền vững trong Docker volume.
"""

import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from src.config import CHAT_DB_PATH

PBKDF2_ITERATIONS = 200_000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_conn() -> sqlite3.Connection:
    CHAT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or not stored_hash.startswith("pbkdf2_sha256$"):
        return False
    try:
        _, iters_str, salt, expected_dk = stored_hash.split("$", 3)
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters_str)
        ).hex()
        return hmac.compare_digest(dk, expected_dk)
    except Exception:
        return False


def init_db() -> None:
    with _get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                google_sub TEXT UNIQUE,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                picture TEXT DEFAULT '',
                password_hash TEXT DEFAULT '',
                auth_provider TEXT DEFAULT 'local',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                mode TEXT DEFAULT 'multi_agent',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                meta_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_conv_user_updated
                ON conversations(user_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_msg_conv
                ON messages(conversation_id, id ASC);
            """
        )

        # Migration nhẹ cho DB cũ đã tạo trước đó (bổ sung cột password_hash & auth_provider nếu thiếu)
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "password_hash" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT DEFAULT ''")
        if "auth_provider" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT DEFAULT 'google'")
        # Dọn các tài khoản local không mật khẩu từ bản demo cũ để đảm bảo bảo mật
        conn.execute("DELETE FROM users WHERE google_sub LIKE 'local:%' AND (password_hash IS NULL OR password_hash = '')")


def _public_user(row: sqlite3.Row | dict) -> dict:
    d = dict(row)
    return {
        "id": d["id"],
        "email": d["email"],
        "name": d["name"],
        "picture": d.get("picture", ""),
        "auth_provider": d.get("auth_provider", "local"),
    }


def upsert_google_user(google_sub: str, email: str, name: str, picture: str = "") -> dict:
    now = _now_iso()
    email_norm = email.strip().lower()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE google_sub = ? OR lower(email) = ?",
            (google_sub, email_norm),
        ).fetchone()
        if row:
            conn.execute(
                """
                UPDATE users
                SET google_sub = ?, email = ?, name = ?, picture = ?,
                    auth_provider = CASE WHEN password_hash <> '' THEN 'both' ELSE 'google' END
                WHERE id = ?
                """,
                (google_sub, email_norm, name, picture, row["id"]),
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            return _public_user(updated)

        uid = "u_" + uuid.uuid4().hex[:12]
        conn.execute(
            """
            INSERT INTO users (id, google_sub, email, name, picture, password_hash, auth_provider, created_at)
            VALUES (?, ?, ?, ?, ?, '', 'google', ?)
            """,
            (uid, google_sub, email_norm, name, picture, now),
        )
        created = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        return _public_user(created)


def register_local_user(email: str, password: str, name: str) -> dict:
    now = _now_iso()
    email_norm = email.strip().lower()
    with _get_conn() as conn:
        exists = conn.execute("SELECT id, auth_provider FROM users WHERE lower(email) = ?", (email_norm,)).fetchone()
        if exists:
            raise ValueError("Email này đã tồn tại trong hệ thống. Vui lòng đăng nhập hoặc dùng nút Google.")
        uid = "u_" + uuid.uuid4().hex[:12]
        pw_hash = hash_password(password)
        conn.execute(
            """
            INSERT INTO users (id, google_sub, email, name, picture, password_hash, auth_provider, created_at)
            VALUES (?, ?, ?, ?, '', ?, 'local', ?)
            """,
            (uid, f"pw:{uid}", email_norm, name.strip(), pw_hash, now),
        )
        created = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        return _public_user(created)


def authenticate_local_user(email: str, password: str) -> tuple[dict | None, str]:
    email_norm = email.strip().lower()
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE lower(email) = ?", (email_norm,)).fetchone()
        if not row:
            return None, "Email chưa được đăng ký hoặc mật khẩu không chính xác."
        if not row["password_hash"]:
            return None, "Tài khoản này đăng ký bằng Google. Vui lòng bấm nút 'Đăng nhập bằng Google' ở trên."
        if not verify_password(password, row["password_hash"]):
            return None, "Email chưa được đăng ký hoặc mật khẩu không chính xác."
        return _public_user(row), ""


def get_user_by_id(user_id: str) -> dict | None:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _public_user(row) if row else None


def ensure_conversation(
    user_id: str,
    conversation_id: str | None,
    first_question: str,
    mode: str = "multi_agent",
) -> str:
    now = _now_iso()
    title = (first_question.strip()[:65] + ("..." if len(first_question.strip()) > 65 else "")) or "Cuộc trò chuyện mới"
    with _get_conn() as conn:
        if conversation_id:
            row = conn.execute(
                "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE conversations SET updated_at = ?, mode = ? WHERE id = ?",
                    (now, mode, conversation_id),
                )
                return conversation_id

        cid = conversation_id if (conversation_id and conversation_id.startswith("conv_")) else ("conv_" + uuid.uuid4().hex[:12])
        conn.execute(
            "INSERT OR REPLACE INTO conversations (id, user_id, title, mode, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (cid, user_id, title, mode, now, now),
        )
        return cid


def append_message(
    conversation_id: str,
    role: str,
    content: str,
    meta: dict[str, Any] | None = None,
) -> None:
    now = _now_iso()
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO messages (conversation_id, role, content, meta_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, role, content, json.dumps(meta or {}, ensure_ascii=False), now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )


def list_conversations(user_id: str, limit: int = 40) -> list[dict]:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.title, c.mode, c.created_at, c.updated_at,
                   (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
            FROM conversations c
            WHERE c.user_id = ?
            ORDER BY c.updated_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_conversation_detail(user_id: str, conversation_id: str) -> dict | None:
    with _get_conn() as conn:
        conv = conn.execute(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not conv:
            return None
        msgs = conn.execute(
            "SELECT id, role, content, meta_json, created_at FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
        formatted = []
        for m in msgs:
            meta = {}
            try:
                meta = json.loads(m["meta_json"] or "{}")
            except Exception:
                pass
            formatted.append({
                "id": m["id"],
                "role": m["role"],
                "content": m["content"],
                "meta": meta,
                "created_at": m["created_at"],
            })
        return {**dict(conv), "messages": formatted}


def get_recent_history_for_llm(user_id: str, conversation_id: str, limit: int = 10) -> list[dict]:
    with _get_conn() as conn:
        conv = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not conv:
            return []
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def delete_conversation(user_id: str, conversation_id: str) -> bool:
    with _get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        return cur.rowcount > 0
