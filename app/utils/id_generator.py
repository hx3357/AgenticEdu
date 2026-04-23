"""
ID 生成工具
"""

import secrets

from app.config import settings


def generate_course_code() -> str:
    """生成课程唯一标识短随机串（不含易混淆字符）"""
    alphabet = settings.course_code_alphabet
    length = settings.course_code_length
    return "".join(secrets.choice(alphabet) for _ in range(length))
