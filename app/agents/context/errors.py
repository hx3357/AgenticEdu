"""
Context 工程相关异常与警告
"""


class ContextSerializationError(Exception):
    """Block 序列化失败时抛出"""

    pass


class BlockDeserializationWarning(Warning):
    """Block 反序列化遇到未知类型或字段缺失时发出（不中断流程）"""

    pass
