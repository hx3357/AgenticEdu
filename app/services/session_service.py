"""
会话服务
"""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import settings
from app.db import get_db


class SessionService:
    """会话持久化服务"""

    def __init__(self):
        self.db = get_db()

    def _next_message_index(self, session_id: int) -> int:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT COALESCE(MAX(message_index), 0) AS max_idx FROM chat_messages WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return int(row["max_idx"]) + 1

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

    def get_session_with_messages(self, session_code: str, user_id: int) -> Optional[Dict[str, Any]]:
        session = self.get_session_by_code(session_code=session_code, user_id=user_id)
        if not session:
            return None
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT role, content, message_index, created_at, sources_json
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY message_index ASC
            """,
            (session["id"],),
        ).fetchall()
        messages: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["sources"] = json.loads(item.pop("sources_json", "[]"))
            messages.append(item)
        session["messages"] = messages
        return session

    def append_message(
        self,
        session_id: int,
        role: str,
        content: str,
        sources: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        idx = self._next_message_index(session_id)
        cursor = self.db.conn.cursor()
        cursor.execute(
            """
            INSERT INTO chat_messages (session_id, role, content, message_index, sources_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, content, idx, json.dumps(sources or [], ensure_ascii=False)),
        )
        now = datetime.utcnow().isoformat()
        cursor.execute(
            """
            UPDATE chat_sessions
            SET updated_at = ?, last_message_at = ?
            WHERE id = ?
            """,
            (now, now, session_id),
        )
        self.db.conn.commit()
        return {
            "session_id": session_id,
            "role": role,
            "content": content,
            "message_index": idx,
            "sources": sources or [],
        }

    def get_message_history_for_llm(self, session_id: int, limit: int) -> List[Dict[str, str]]:
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT role, content
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY message_index DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        # 倒序取回后反转，保持时间正序
        history = [dict(row) for row in reversed(rows)]
        return [{"role": row["role"], "content": row["content"]} for row in history if row["role"] != "system"]

    def reset_session_messages(self, session_id: int) -> None:
        cursor = self.db.conn.cursor()
        cursor.execute(
            "DELETE FROM chat_messages WHERE session_id = ? AND role != 'system'",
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


session_service = SessionService()
