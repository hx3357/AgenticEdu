"""
ContextBlock 类型枚举
"""

from enum import Enum


class BlockType(str, Enum):
    """Block 的类型，禁止使用裸字符串"""

    QUESTION = "question"
    ANSWER = "answer"
    FUNCTION = "function"
    RETURN = "return"
    TOOL = "tool"
    TOOL_RETURN = "tool_return"
