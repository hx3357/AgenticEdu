"""
ContextBlock 角色枚举
"""

from enum import Enum


class BlockRole(str, Enum):
    """Block 的角色，直接沿用 LLM 协议术语"""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
