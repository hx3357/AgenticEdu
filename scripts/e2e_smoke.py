import base64
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:34567"
API = BASE + "/api/v1"

s = requests.Session()


def login(username: str, password: str):
    resp = s.post(API + "/auth/login", json={"username": username, "password": password}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], data["user"]


def main():
    teacher_token, teacher_user = login("teacher", "teacher123")
    student_token, student_user = login("student", "student123")
    admin_token, admin_user = login("admin", "admin123")
    print("LOGIN_OK", teacher_user["role"], student_user["role"], admin_user["role"])

    course_id = f"se_demo_{int(time.time())}"
    course_payload = {
        "course_id": course_id,
        "course_name": "Software Engineering Demo",
        "description": "You are a study assistant for software engineering topics.",
        "class_time": "Wed 10:00-12:00",
        "semester": "2026 Spring",
        "department": "School of Information and Software Engineering",
    }
    headers_teacher = {"Authorization": f"Bearer {teacher_token}"}
    resp = s.post(API + "/courses", headers=headers_teacher, json=course_payload, timeout=30)
    resp.raise_for_status()
    print("CREATE_COURSE_OK", resp.json().get("course", {}).get("course_code"))

    png_base64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO5n3b4AAAAASUVORK5CYII="
    thumb_path = Path("data") / "test_thumb.png"
    thumb_path.write_bytes(base64.b64decode(png_base64))
    with open(thumb_path, "rb") as f:
        resp = s.post(
            API + f"/courses/{course_id}/thumbnail",
            headers=headers_teacher,
            files={"file": ("thumb.png", f, "image/png")},
            timeout=30,
        )
    resp.raise_for_status()
    print("UPLOAD_THUMB_OK", resp.json().get("thumbnail_path"))

    pdf_path = Path("data") / "test_material.pdf"
    with open(pdf_path, "rb") as f:
        resp = s.post(
            API + f"/courses/{course_id}/upload",
            headers=headers_teacher,
            files={"files": ("test_material.pdf", f, "application/pdf")},
            data={"course_name": "Software Engineering Demo"},
            timeout=60,
        )
    resp.raise_for_status()
    print("UPLOAD_MATERIAL_OK", resp.json().get("total_chunks"))

    headers_student = {"Authorization": f"Bearer {student_token}"}
    resp = s.get(API + "/courses", headers=headers_student, timeout=30)
    resp.raise_for_status()
    print("STUDENT_LIST_COURSES_OK", len(resp.json()))

    resp = s.get(API + f"/courses/{course_id}/sessions", headers=headers_student, timeout=30)
    resp.raise_for_status()
    sessions_data = resp.json()
    default_session_id = sessions_data["default_session_id"]
    print("DEFAULT_SESSION_OK", default_session_id)

    ask_payload = {
        "course_id": course_id,
        "session_id": default_session_id,
        "question": "What does this course mainly cover?",
    }
    resp = s.post(API + "/ask", headers=headers_student, json=ask_payload, timeout=60)
    resp.raise_for_status()
    ask_data = resp.json()
    print("ASK_DEFAULT_SESSION_OK", ask_data.get("session_id"), len(ask_data.get("answer", "")))

    resp = s.post(
        API + f"/courses/{course_id}/sessions",
        headers=headers_student,
        json={"title": "Second Session"},
        timeout=30,
    )
    resp.raise_for_status()
    new_session_id = resp.json()["session"]["session_code"]
    print("CREATE_NEW_SESSION_OK", new_session_id)

    resp = s.get(API + f"/sessions/{new_session_id}", headers=headers_student, timeout=30)
    resp.raise_for_status()
    messages_new = resp.json()["session"]["messages"]
    print("NEW_SESSION_ISOLATION_OK", len(messages_new))

    resp = s.post(API + f"/sessions/{default_session_id}/reset", headers=headers_student, timeout=30)
    resp.raise_for_status()
    print("RESET_SESSION_OK", resp.json().get("session_id"))

    resp = s.get(API + f"/sessions/{default_session_id}", headers=headers_student, timeout=30)
    resp.raise_for_status()
    messages_after_reset = resp.json()["session"]["messages"]
    print("RESET_RESULT_MESSAGES", len(messages_after_reset))

    headers_admin = {"Authorization": f"Bearer {admin_token}"}
    resp = s.get(API + "/system/info", headers=headers_admin, timeout=30)
    resp.raise_for_status()
    print("SYSTEM_INFO_OK", json.dumps(resp.json()))

    print("E2E_DONE", course_id)


if __name__ == "__main__":
    main()
