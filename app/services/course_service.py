"""
课程服务
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.db import get_db


class CourseService:
    """课程持久化服务"""

    def __init__(self):
        self.db = get_db()

    def create_course(
        self,
        course_code: str,
        course_name: str,
        description: str,
        class_time: str,
        semester: str,
        department: str,
        teacher_id: Optional[int] = None,
        thumbnail_path: str = "",
    ) -> Dict[str, Any]:
        cursor = self.db.conn.cursor()
        cursor.execute(
            """
            INSERT INTO courses (
                course_code, course_name, description, thumbnail_path,
                class_time, semester, department, teacher_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_code,
                course_name,
                description,
                thumbnail_path,
                class_time,
                semester,
                department,
                teacher_id,
            ),
        )
        self.db.conn.commit()
        return self.get_course_by_id(cursor.lastrowid)

    def list_courses(self) -> List[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT c.*, COALESCE(COUNT(m.id), 0) AS material_count
            FROM courses c
            LEFT JOIN course_materials m ON m.course_id = c.id
            GROUP BY c.id
            ORDER BY c.created_at DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def get_course_by_id(self, course_id: int) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT * FROM courses WHERE id = ?",
            (course_id,),
        ).fetchone()
        return dict(row) if row else None

    def get_course_by_code(self, course_code: str) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT * FROM courses WHERE course_code = ?",
            (course_code,),
        ).fetchone()
        return dict(row) if row else None

    def update_course(self, course_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not payload:
            return self.get_course_by_id(course_id)

        allowed_fields = {
            "course_name",
            "description",
            "thumbnail_path",
            "class_time",
            "semester",
            "department",
            "teacher_id",
        }
        update_fields = {k: v for k, v in payload.items() if k in allowed_fields}
        if not update_fields:
            return self.get_course_by_id(course_id)

        update_fields["updated_at"] = datetime.utcnow().isoformat()
        set_clause = ", ".join([f"{field} = ?" for field in update_fields.keys()])
        values = list(update_fields.values())
        values.append(course_id)

        cursor = self.db.conn.cursor()
        cursor.execute(f"UPDATE courses SET {set_clause} WHERE id = ?", values)
        self.db.conn.commit()
        return self.get_course_by_id(course_id)

    def delete_course(self, course_id: int) -> bool:
        cursor = self.db.conn.cursor()
        cursor.execute("DELETE FROM courses WHERE id = ?", (course_id,))
        self.db.conn.commit()
        return cursor.rowcount > 0

    def add_course_material(
        self,
        course_id: int,
        file_name: str,
        file_path: str,
        chunk_count: int,
        status: str = "ready",
    ) -> Dict[str, Any]:
        cursor = self.db.conn.cursor()
        cursor.execute(
            """
            INSERT INTO course_materials (course_id, file_name, file_path, status, chunk_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (course_id, file_name, file_path, status, chunk_count),
        )
        self.db.conn.commit()
        material_id = cursor.lastrowid
        row = cursor.execute("SELECT * FROM course_materials WHERE id = ?", (material_id,)).fetchone()
        return dict(row)

    def list_course_materials(self, course_id: int) -> List[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        rows = cursor.execute(
            """
            SELECT * FROM course_materials
            WHERE course_id = ?
            ORDER BY created_at DESC
            """,
            (course_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def delete_course_material(self, material_id: int, course_id: int) -> Optional[Dict[str, Any]]:
        cursor = self.db.conn.cursor()
        row = cursor.execute(
            "SELECT * FROM course_materials WHERE id = ? AND course_id = ?",
            (material_id, course_id),
        ).fetchone()
        if not row:
            return None
        cursor.execute("DELETE FROM course_materials WHERE id = ?", (material_id,))
        self.db.conn.commit()
        return dict(row)


course_service = CourseService()
