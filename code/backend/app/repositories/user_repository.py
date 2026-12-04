import logging

from app.db.database import pool
from app.services import auth_service

logger = logging.getLogger("users")

# Tài khoản mặc định seed khi khởi động (đổi mật khẩu ở môi trường thật).
DEFAULT_USERS = [
    {"username": "admin", "password": "admin123", "role": "admin"},
    {"username": "doctor", "password": "doctor123", "role": "doctor"},
]


def get_user(username):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, username, password_hash, role, auth_version FROM users WHERE username = %s", (username,)
        ).fetchone()


def get_session_user(user_id):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, username, role, auth_version FROM users WHERE id = %s", (user_id,),
        ).fetchone()


def create_user(username, password, role):
    with pool.connection() as conn:
        result = conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s) "
            "ON CONFLICT (username) DO NOTHING",
            (username, auth_service.hash_password(password), role),
        )
        return result.rowcount > 0


def list_users():
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT username, role, created_at FROM users ORDER BY created_at"
        ).fetchall()
    return [dict(r) for r in rows]


def set_password(username, password):
    with pool.connection() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = %s, auth_version = auth_version + 1 WHERE username = %s",
            (auth_service.hash_password(password), username),
        )
        return cur.rowcount > 0


def delete_user(username):
    with pool.connection() as conn:
        conn.execute("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE")
        target = conn.execute("SELECT role FROM users WHERE username = %s", (username,)).fetchone()
        if target is None:
            return "missing"
        if target["role"] == "admin":
            total = conn.execute("SELECT count(*) AS total FROM users WHERE role = 'admin'").fetchone()["total"]
            if total <= 1:
                return "last_admin"
        conn.execute("DELETE FROM users WHERE username = %s", (username,))
        return "deleted"


def seed_users():
    for u in DEFAULT_USERS:
        if get_user(u["username"]) is None:
            create_user(u["username"], u["password"], u["role"])
            logger.warning("Seed user mac dinh: %s (role=%s)", u["username"], u["role"])
