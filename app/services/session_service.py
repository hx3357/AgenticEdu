"""
会话持久化服务（纯 DB CRUD 层）

职责：
  - chat_sessions 表的增删查
  - context_blocks 表的增删查改

不包含任何业务逻辑（LLM history 格式化、system prompt 保留等）——
这些逻辑全部由 ContextManager 承担。
"""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import settings
from app.db import get_db


class SessionService:
    """会话与 context block 的数据库交互层"""

    def __init__(self):
        self.db = get_db()

    # ==================================================================
    # chat_sessions CRUD
    # ==================================================================

    def create_session(
        self,
        course_id: int,
        user_id: int,
        title: Optional[str] = None,
        is_default: bool = False,
    ) -> Dict[str, Any]:
        cursor = self.db.conn.cursor()
        session_code = str(uuid.uuid4())
        session_title = title or settings.default_session_title

        if is_default:
            cursor.execute(
                "UPDATE chat_sessions SET is_default = 0 WHERE course_id = ? AND user_id = ?",
                (course_id, user_id),
            )

        cursor.execute(
            """
            INSERT INTO chat_sessions (
                session_code, course_id, user_id, title, is_default, last_message_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session_code,
                course_id,
                user_id,
                session_title,
                1 if is_default else 0,
                None,
            ),
        )
        self.db.conn.commit()
        return self.get_session_by_code(session_code, user_id=user_id)

    def list_sessions(self, course_id: int, user_id: int) -> List[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT *
            FROM chat_sessions
            WHERE course_id = ? AND user_id = ?
            ORDER BY is_default DESC, updated_at DESC, created_at DESC
            """,
            (course_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_session_by_code(self, session_code: str, user_id: int) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            """
            SELECT *
            FROM chat_sessions
            WHERE session_code = ? AND user_id = ?
            """,
            (session_code, user_id),
        ).fetchone()
        return dict(row) if row else None

    def ensure_default_session(self, course_id: int, user_id: int) -> Dict[str, Any]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            """
            SELECT *
            FROM chat_sessions
            WHERE course_id = ? AND user_id = ? AND is_default = 1
            LIMIT 1
            """,
            (course_id, user_id),
        ).fetchone()
        if row:
            return dict(row)
        return self.create_session(
            course_id=course_id,
            user_id=user_id,
            title=settings.default_session_title,
            is_default=True,
        )

    def get_session_with_blocks(self, session_code: str, user_id: int) -> Optional[Dict[str, Any]]:
        """获取 session 信息及其全部 context_blocks 原始行（反序列化由 ContextManager 负责）"""
        session = self.get_session_by_code(session_code=session_code, user_id=user_id)
        if not session:
            return None
        rows = self.list_blocks(session["id"])
        session["blocks"] = rows
        return session

    def delete_session(self, session_id: int, user_id: int) -> bool:
        cursor = self.db.conn.cursor()
        cursor.execute(
            "DELETE FROM chat_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
        self.db.conn.commit()
        return cursor.rowcount > 0

    def touch_session(self, session_id: int) -> None:
        cursor = self.db.conn.cursor()
        cursor.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
            (datetime.utcnow().isoformat(), session_id),
        )
        self.db.conn.commit()

    def _update_session_timestamp(self, session_id: int) -> None:
        """写入 block 后同步更新 session 时间戳"""
        now = datetime.utcnow().isoformat()
        self.db.conn.cursor().execute(
            "UPDATE chat_sessions SET updated_at = ?, last_message_at = ? WHERE id = ?",
            (now, now, session_id),
        )

    # ==================================================================
    # context_blocks CRUD
    # ==================================================================

    def next_block_index(self, session_id: int) -> int:
        """返回下一个可用的 block_index"""
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT COALESCE(MAX(block_index), -1) AS max_idx FROM context_blocks WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return int(row["max_idx"]) + 1

    def insert_block(self, session_id: int, row: Dict[str, Any]) -> None:
        """
        插入一行 context_block。
        row 格式由 ContextBlock.to_row() 产生：
          {block_id, block_index, role, block_type, content, payload_json, created_at}
        """
        cursor = self.db.conn.cursor()
        cursor.execute(
            """
            INSERT INTO context_blocks
                (session_id, block_id, block_index, role, block_type, content, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                row["block_id"],
                row["block_index"],
                row["role"],
                row["block_type"],
                row["content"],
                row.get("payload_json", "{}"),
                row.get("created_at", datetime.utcnow().isoformat()),
            ),
        )
        self._update_session_timestamp(session_id)
        self.db.conn.commit()

    def list_blocks(self, session_id: int) -> List[Dict[str, Any]]:
        """按 block_index 升序返回 session 的全部 context_blocks 原始行"""
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT block_id, block_index, role, block_type, content, payload_json, created_at
            FROM context_blocks
            WHERE session_id = ?
            ORDER BY block_index ASC
            """,
            (session_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def update_block_payload(self, session_id: int, block_id: str, payload: Dict[str, Any]) -> None:
        """更新指定 block 的 payload_json（用于 reference 回写等）"""
        cursor = self.db.conn.cursor()
        cursor.execute(
            """
            UPDATE context_blocks
            SET payload_json = ?
            WHERE session_id = ? AND block_id = ?
            """,
            (json.dumps(payload, ensure_ascii=False), session_id, block_id),
        )
        self.db.conn.commit()

    def clear_blocks(self, session_id: int) -> None:
        """清空 session 的全部 context_blocks"""
        cursor = self.db.conn.cursor()
        cursor.execute(
            "DELETE FROM context_blocks WHERE session_id = ?",
            (session_id,),
        )
        cursor.execute(
            """
            UPDATE chat_sessions
            SET updated_at = ?, last_message_at = NULL
            WHERE id = ?
            """,
            (datetime.utcnow().isoformat(), session_id),
        )
        self.db.conn.commit()


session_service = SessionService()
