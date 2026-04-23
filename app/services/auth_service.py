"""
认证与权限服务
"""

import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.config import settings
from app.db import get_db


class AuthService:
    """基础认证服务（JWT + RBAC）"""

    ROLE_ADMIN = "admin"
    ROLE_TEACHER = "teacher"
    ROLE_STUDENT = "student"
    ROLES = {ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT}

    def __init__(self):
        self.db = get_db()

    def _hash_password(self, password: str) -> str:
        key = settings.password_salt.encode("utf-8")
        value = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), key, 200000)
        return value.hex()

    def verify_password(self, password: str, password_hash: str) -> bool:
        return hmac.compare_digest(self._hash_password(password), password_hash)

    def create_user(self, username: str, password: str, role: str) -> Dict[str, Any]:
        if role not in self.ROLES:
            raise ValueError(f"不支持的角色: {role}")

        cursor = self.db.conn.cursor()
        cursor.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, self._hash_password(password), role),
        )
        self.db.conn.commit()
        user_id = cursor.lastrowid
        return self.get_user_by_id(user_id)

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT id, username, role, created_at, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not row:
            return None
        return dict(row)

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT id, username, role, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        return dict(row)

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        user = self.get_user_by_username(username)
        if not user:
            return None
        if not self.verify_password(password, user["password_hash"]):
            return None
        user.pop("password_hash", None)
        return user

    def _b64url_encode(self, raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("utf-8")

    def _b64url_decode(self, data: str) -> bytes:
        padding = "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(data + padding)

    def create_access_token(self, user: Dict[str, Any]) -> str:
        header = {"alg": settings.jwt_algorithm, "typ": "JWT"}
        expire_time = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
        payload = {
            "sub": str(user["id"]),
            "username": user["username"],
            "role": user["role"],
            "exp": int(expire_time.timestamp()),
        }

        header_b64 = self._b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        payload_b64 = self._b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        unsigned_token = f"{header_b64}.{payload_b64}"

        signature = hmac.new(
            settings.jwt_secret_key.encode("utf-8"),
            unsigned_token.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        signature_b64 = self._b64url_encode(signature)
        return f"{unsigned_token}.{signature_b64}"

    def decode_access_token(self, token: str) -> Dict[str, Any]:
        try:
            header_b64, payload_b64, signature_b64 = token.split(".")
        except ValueError as exc:
            raise ValueError("Token 格式错误") from exc

        unsigned_token = f"{header_b64}.{payload_b64}"
        expected_signature = hmac.new(
            settings.jwt_secret_key.encode("utf-8"),
            unsigned_token.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        expected_signature_b64 = self._b64url_encode(expected_signature)

        if not hmac.compare_digest(expected_signature_b64, signature_b64):
            raise ValueError("Token 签名无效")

        payload = json.loads(self._b64url_decode(payload_b64).decode("utf-8"))
        if int(payload["exp"]) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token 已过期")
        return payload

    def list_users(
        self,
        search: Optional[str] = None,
        role: Optional[str] = None,
        offset: int = 0,
        limit: int = 10,
    ) -> tuple[list[Dict[str, Any]], int]:
        """分页查询用户列表（不含 password_hash）"""
        cursor = self.db.conn.cursor()
        conditions: list[str] = []
        params: list[Any] = []

        if search:
            conditions.append("username LIKE ?")
            params.append(f"%{search}%")
        if role:
            conditions.append("role = ?")
            params.append(role)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        total: int = cursor.execute(
            f"SELECT COUNT(1) AS cnt FROM users {where_clause}", params
        ).fetchone()["cnt"]

        rows = cursor.execute(
            f"SELECT id, username, role, created_at FROM users {where_clause} ORDER BY id ASC LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()

        return [dict(row) for row in rows], total

    def update_user(
        self,
        user_id: int,
        username: Optional[str] = None,
        password: Optional[str] = None,
        role: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """更新用户字段，只更新非 None 的参数"""
        if role is not None and role not in self.ROLES:
            raise ValueError(f"不支持的角色: {role}")

        fields: list[str] = []
        params: list[Any] = []

        if username is not None:
            fields.append("username = ?")
            params.append(username)
        if password is not None:
            fields.append("password_hash = ?")
            params.append(self._hash_password(password))
        if role is not None:
            fields.append("role = ?")
            params.append(role)

        if not fields:
            return self.get_user_by_id(user_id)

        params.append(user_id)
        cursor = self.db.conn.cursor()
        cursor.execute(
            f"UPDATE users SET {', '.join(fields)} WHERE id = ?",
            params,
        )
        self.db.conn.commit()
        return self.get_user_by_id(user_id)

    def delete_user(self, user_id: int) -> bool:
        """删除用户，依赖外键级联处理关联数据"""
        cursor = self.db.conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.db.conn.commit()
        return cursor.rowcount > 0

    def ensure_seed_users(self) -> None:
        """确保初始化测试账号存在"""
        seed_users = [
            ("admin", "admin123", self.ROLE_ADMIN),
            ("teacher", "teacher123", self.ROLE_TEACHER),
            ("student", "student123", self.ROLE_STUDENT),
        ]
        cursor = self.db.conn.cursor()
        for username, password, role in seed_users:
            existed = cursor.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if not existed:
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    (username, self._hash_password(password), role),
                )
        self.db.conn.commit()


auth_service = AuthService()
