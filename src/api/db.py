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
from datetime import datetime, timedelta, timezone
from typing import Any

from src.config import CHAT_DB_PATH, is_admin_email

PBKDF2_ITERATIONS = 200_000
VN_TZ = timezone(timedelta(hours=7))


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

            CREATE TABLE IF NOT EXISTS sync_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER NOT NULL DEFAULT 0,
                interval_hours INTEGER NOT NULL DEFAULT 168,
                run_hour INTEGER NOT NULL DEFAULT 2,
                auto_rebuild_vector INTEGER NOT NULL DEFAULT 1,
                auto_reload_neo4j INTEGER NOT NULL DEFAULT 1,
                last_run_at TEXT DEFAULT '',
                next_run_at TEXT DEFAULT '',
                updated_at TEXT NOT NULL,
                updated_by TEXT DEFAULT 'system'
            );

            CREATE TABLE IF NOT EXISTS sync_history (
                id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                finished_at TEXT DEFAULT '',
                duration_ms REAL DEFAULT 0,
                trigger_type TEXT NOT NULL DEFAULT 'manual',
                triggered_by TEXT DEFAULT 'system',
                dry_run INTEGER NOT NULL DEFAULT 0,
                force_rebuild INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'running',
                total_checked INTEGER DEFAULT 0,
                fetched_ok INTEGER DEFAULT 0,
                failed_count INTEGER DEFAULT 0,
                changed_count INTEGER DEFAULT 0,
                reembedded_chunks INTEGER DEFAULT 0,
                neo4j_reloaded INTEGER DEFAULT 0,
                changed_details_json TEXT DEFAULT '[]',
                failed_details_json TEXT DEFAULT '[]',
                summary TEXT DEFAULT '',
                error_message TEXT DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_sync_history_started
                ON sync_history(started_at DESC);
            """
        )

        # Đảm bảo luôn có 1 dòng cấu hình mặc định trong sync_settings
        now = _now_iso()
        conn.execute(
            """
            INSERT OR IGNORE INTO sync_settings
                (id, enabled, interval_hours, run_hour, auto_rebuild_vector, auto_reload_neo4j,
                 last_run_at, next_run_at, updated_at, updated_by)
            VALUES (1, 0, 168, 2, 1, 1, '', '', ?, 'system')
            """,
            (now,),
        )

        # Migration nhẹ cho sync_settings (bổ sung run_minute & interval_minutes để nhập tay giờ:phút và chu kỳ tùy ý)
        sync_cols = {row["name"] for row in conn.execute("PRAGMA table_info(sync_settings)").fetchall()}
        if "run_minute" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN run_minute INTEGER NOT NULL DEFAULT 0")
        if "interval_minutes" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN interval_minutes INTEGER NOT NULL DEFAULT 0")
            conn.execute("UPDATE sync_settings SET interval_minutes = interval_hours * 60 WHERE interval_minutes <= 0")
        if "relay_url" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN relay_url TEXT DEFAULT ''")
        if "relay_token" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN relay_token TEXT DEFAULT ''")
        if "relay_mode" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN relay_mode TEXT DEFAULT 'relay'")
        if "collector_token" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN collector_token TEXT DEFAULT ''")
        if "collector_last_seen" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN collector_last_seen TEXT DEFAULT ''")
        if "collector_host" not in sync_cols:
            conn.execute("ALTER TABLE sync_settings ADD COLUMN collector_host TEXT DEFAULT ''")
        # Tự sinh collector_token ngẫu nhiên nếu chưa có
        tok_row = conn.execute("SELECT collector_token FROM sync_settings WHERE id = 1").fetchone()
        if tok_row and not (tok_row["collector_token"] or "").strip():
            conn.execute(
                "UPDATE sync_settings SET collector_token = ? WHERE id = 1",
                (os.urandom(24).hex(),),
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
        "is_admin": is_admin_email(d.get("email")),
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


# ==================== CẤU HÌNH & LỊCH SỬ TỰ ĐỘNG CẬP NHẬT DVCQG ====================

def compute_next_run_iso(
    interval_minutes: int,
    run_hour_vn: int,
    run_minute_vn: int = 0,
    *,
    after_run: bool = False,
    now_utc: datetime | None = None,
) -> str:
    now = now_utc or datetime.now(timezone.utc)
    mins = max(5, int(interval_minutes))
    hour_vn = max(0, min(23, int(run_hour_vn)))
    minute_vn = max(0, min(59, int(run_minute_vn)))

    now_vn = now.astimezone(VN_TZ)

    # Nếu chu kỳ < 1 ngày (theo phút hoặc giờ):
    if mins < 1440:
        if after_run:
            return (now + timedelta(minutes=mins)).isoformat()
        # Nếu người dùng đặt khung giờ cụ thể sắp tới trong vòng chu kỳ, ưu tiên chạy đúng giờ:phút đó
        today_slot = now_vn.replace(hour=hour_vn, minute=minute_vn, second=0, microsecond=0)
        if today_slot > now_vn + timedelta(seconds=20) and (today_slot - now_vn) <= timedelta(minutes=mins):
            return today_slot.astimezone(timezone.utc).isoformat()
        return (now + timedelta(minutes=mins)).isoformat()

    # Nếu chu kỳ >= 1 ngày (theo ngày/tuần): căn đúng giờ:phút Việt Nam (UTC+7)
    days_step = max(1, round(mins / 1440))
    if after_run:
        target_vn = (now_vn + timedelta(days=days_step)).replace(
            hour=hour_vn, minute=minute_vn, second=0, microsecond=0
        )
    else:
        today_slot = now_vn.replace(hour=hour_vn, minute=minute_vn, second=0, microsecond=0)
        if today_slot > now_vn + timedelta(seconds=20):
            target_vn = today_slot
        else:
            target_vn = today_slot + timedelta(days=days_step)
    return target_vn.astimezone(timezone.utc).isoformat()


def _format_sync_settings(row: sqlite3.Row | dict, *, include_secret: bool = False) -> dict[str, Any]:
    d = dict(row)
    interval_mins = int(d.get("interval_minutes") or 0)
    if interval_mins <= 0:
        interval_mins = max(60, int(d.get("interval_hours") or 168) * 60)
    raw_token = str(d.get("relay_token") or "")
    last_seen = str(d.get("collector_last_seen") or "")
    collector_online = False
    if last_seen:
        try:
            delta_sec = (datetime.now(timezone.utc) - datetime.fromisoformat(last_seen)).total_seconds()
            collector_online = delta_sec <= 35
        except Exception:
            collector_online = False
    out = {
        "enabled": bool(d["enabled"]),
        "interval_hours": max(1, round(interval_mins / 60)),
        "interval_minutes": interval_mins,
        "run_hour": int(d.get("run_hour") or 0),
        "run_minute": int(d.get("run_minute") or 0),
        "auto_rebuild_vector": bool(d["auto_rebuild_vector"]),
        "auto_reload_neo4j": bool(d["auto_reload_neo4j"]),
        "relay_url": str(d.get("relay_url") or ""),
        "relay_mode": str(d.get("relay_mode") or "relay"),
        "relay_token_set": bool(raw_token),
        "collector_online": collector_online,
        "collector_last_seen": last_seen,
        "collector_host": str(d.get("collector_host") or ""),
        "last_run_at": d.get("last_run_at") or "",
        "next_run_at": d.get("next_run_at") or "",
        "updated_at": d.get("updated_at") or "",
        "updated_by": d.get("updated_by") or "system",
    }
    if include_secret:
        out["relay_token"] = raw_token
        out["collector_token"] = str(d.get("collector_token") or "")
    return out


def get_collector_token() -> str:
    with _get_conn() as conn:
        row = conn.execute("SELECT collector_token FROM sync_settings WHERE id = 1").fetchone()
        if not row or not (row["collector_token"] or "").strip():
            new_tok = os.urandom(24).hex()
            conn.execute("UPDATE sync_settings SET collector_token = ? WHERE id = 1", (new_tok,))
            return new_tok
        return str(row["collector_token"])


def verify_collector_token(provided: str | None) -> bool:
    if not provided:
        return False
    expected = get_collector_token()
    return hmac.compare_digest(expected, provided.strip())


def touch_collector_heartbeat(host: str = "") -> dict[str, Any]:
    now = _now_iso()
    clean_host = (host or "").strip()[:80]
    with _get_conn() as conn:
        if clean_host:
            conn.execute(
                "UPDATE sync_settings SET collector_last_seen = ?, collector_host = ? WHERE id = 1",
                (now, clean_host),
            )
        else:
            conn.execute(
                "UPDATE sync_settings SET collector_last_seen = ? WHERE id = 1",
                (now,),
            )
        row = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        return _format_sync_settings(row, include_secret=False)


def get_sync_settings(*, include_secret: bool = False) -> dict[str, Any]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        if not row:
            init_db()
            row = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        return _format_sync_settings(row, include_secret=include_secret)


def update_sync_settings(
    *,
    enabled: bool,
    interval_minutes: int,
    run_hour: int,
    run_minute: int = 0,
    auto_rebuild_vector: bool,
    auto_reload_neo4j: bool,
    updated_by: str,
    relay_url: str | None = None,
    relay_token: str | None = None,
    relay_mode: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    mins = max(5, min(43200, int(interval_minutes)))
    hours_compat = max(1, round(mins / 60))
    next_run = compute_next_run_iso(mins, run_hour, run_minute, after_run=False) if enabled else ""
    with _get_conn() as conn:
        cur_row = conn.execute("SELECT relay_url, relay_token, relay_mode FROM sync_settings WHERE id = 1").fetchone()
        cur_url = str(cur_row["relay_url"] or "") if cur_row else ""
        cur_token = str(cur_row["relay_token"] or "") if cur_row else ""
        cur_mode = str(cur_row["relay_mode"] or "relay") if cur_row else "relay"

        final_url = cur_url if relay_url is None else relay_url.strip()
        # Chỉ ghi đè token nếu admin nhập chuỗi mới (trống = giữ nguyên token cũ; '__CLEAR__' = xóa)
        if relay_token is None or relay_token == "":
            final_token = cur_token
        elif relay_token == "__CLEAR__":
            final_token = ""
        else:
            final_token = relay_token.strip()
        final_mode = relay_mode if relay_mode in ("relay", "export") else cur_mode

        conn.execute(
            """
            UPDATE sync_settings
            SET enabled = ?, interval_hours = ?, interval_minutes = ?,
                run_hour = ?, run_minute = ?,
                auto_rebuild_vector = ?, auto_reload_neo4j = ?,
                relay_url = ?, relay_token = ?, relay_mode = ?,
                next_run_at = ?, updated_at = ?, updated_by = ?
            WHERE id = 1
            """,
            (
                1 if enabled else 0,
                hours_compat,
                mins,
                int(run_hour),
                int(run_minute),
                1 if auto_rebuild_vector else 0,
                1 if auto_reload_neo4j else 0,
                final_url,
                final_token,
                final_mode,
                next_run,
                now,
                updated_by,
            ),
        )
        row = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        return _format_sync_settings(row, include_secret=False)


def mark_sync_schedule_ran(ran_at_iso: str) -> dict[str, Any]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        if not row:
            return get_sync_settings()
        formatted = _format_sync_settings(row)
        enabled = formatted["enabled"]
        next_run = (
            compute_next_run_iso(
                formatted["interval_minutes"],
                formatted["run_hour"],
                formatted["run_minute"],
                after_run=True,
            )
            if enabled
            else ""
        )
        conn.execute(
            "UPDATE sync_settings SET last_run_at = ?, next_run_at = ? WHERE id = 1",
            (ran_at_iso, next_run),
        )
        updated = conn.execute("SELECT * FROM sync_settings WHERE id = 1").fetchone()
        return _format_sync_settings(updated)


def mark_stale_running_syncs_failed() -> None:
    now = _now_iso()
    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE sync_history
            SET status = 'failed', finished_at = ?,
                summary = 'Phiên đồng bộ bị gián đoạn do máy chủ khởi động lại.',
                error_message = 'Interrupted by server restart'
            WHERE status = 'running'
            """,
            (now,),
        )


def create_sync_run(
    *,
    trigger_type: str,
    triggered_by: str,
    dry_run: bool,
    force_rebuild: bool,
    started_at: str | None = None,
) -> str:
    run_id = "sync_" + uuid.uuid4().hex[:12]
    started = started_at or _now_iso()
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sync_history
                (id, started_at, trigger_type, triggered_by, dry_run, force_rebuild, status, summary)
            VALUES (?, ?, ?, ?, ?, ?, 'running', 'Đang kéo dữ liệu từ Cổng DVCQG...')
            """,
            (
                run_id,
                started,
                trigger_type,
                triggered_by,
                1 if dry_run else 0,
                1 if force_rebuild else 0,
            ),
        )
    return run_id


def _format_sync_row(row: sqlite3.Row | dict) -> dict[str, Any]:
    d = dict(row)
    try:
        changed_details = json.loads(d.get("changed_details_json") or "[]")
    except Exception:
        changed_details = []
    try:
        failed_details = json.loads(d.get("failed_details_json") or "[]")
    except Exception:
        failed_details = []
    return {
        "id": d["id"],
        "started_at": d["started_at"],
        "finished_at": d.get("finished_at") or "",
        "duration_ms": float(d.get("duration_ms") or 0),
        "trigger_type": d.get("trigger_type") or "manual",
        "triggered_by": d.get("triggered_by") or "system",
        "dry_run": bool(d.get("dry_run")),
        "force_rebuild": bool(d.get("force_rebuild")),
        "status": d.get("status") or "unknown",
        "total_checked": int(d.get("total_checked") or 0),
        "fetched_ok": int(d.get("fetched_ok") or 0),
        "failed_count": int(d.get("failed_count") or 0),
        "changed_count": int(d.get("changed_count") or 0),
        "reembedded_chunks": int(d.get("reembedded_chunks") or 0),
        "neo4j_reloaded": bool(d.get("neo4j_reloaded")),
        "changed_details": changed_details,
        "failed_details": failed_details,
        "summary": d.get("summary") or "",
        "error_message": d.get("error_message") or "",
    }


def finish_sync_run(
    *,
    run_id: str,
    status: str,
    finished_at: str,
    duration_ms: float,
    total_checked: int,
    fetched_ok: int,
    failed_count: int,
    changed_count: int,
    reembedded_chunks: int,
    neo4j_reloaded: bool,
    changed_details: list[dict[str, Any]],
    failed_details: list[dict[str, Any]],
    summary: str,
    error_message: str = "",
) -> dict[str, Any]:
    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE sync_history
            SET status = ?, finished_at = ?, duration_ms = ?,
                total_checked = ?, fetched_ok = ?, failed_count = ?, changed_count = ?,
                reembedded_chunks = ?, neo4j_reloaded = ?,
                changed_details_json = ?, failed_details_json = ?,
                summary = ?, error_message = ?
            WHERE id = ?
            """,
            (
                status,
                finished_at,
                float(duration_ms),
                int(total_checked),
                int(fetched_ok),
                int(failed_count),
                int(changed_count),
                int(reembedded_chunks),
                1 if neo4j_reloaded else 0,
                json.dumps(changed_details, ensure_ascii=False),
                json.dumps(failed_details, ensure_ascii=False),
                summary,
                error_message,
                run_id,
            ),
        )
        row = conn.execute("SELECT * FROM sync_history WHERE id = ?", (run_id,)).fetchone()
        return _format_sync_row(row)


def list_sync_history(limit: int = 30) -> list[dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sync_history ORDER BY started_at DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [_format_sync_row(r) for r in rows]


def get_sync_run_detail(run_id: str) -> dict[str, Any] | None:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM sync_history WHERE id = ?", (run_id,)).fetchone()
        return _format_sync_row(row) if row else None
