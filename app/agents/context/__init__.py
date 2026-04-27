"""
app.agents.context 包

提供上下文工程的核心抽象：
  BlockRole, BlockType, ContextBlock (及子类), Context,
  ContextManager (抽象) / DbContextManager / MemoryContextManager
"""

from app.agents.context.block_types import BlockType
from app.agents.context.blocks import (
    AnswerBlock,
    BLOCK_REGISTRY,
    ContextBlock,
    FunctionBlock,
    QuestionBlock,
    ReferenceChunk,
    ReturnBlock,
    ToolBlock,
    ToolReturnBlock,
)
from app.agents.context.context import Context
from app.agents.context.errors import BlockDeserializationWarning, ContextSerializationError
from app.agents.context.manager import (
    ContextManager,
    DbContextManager,
    MemoryContextManager,
)
from app.agents.context.roles import BlockRole

__all__ = [
    "BlockRole",
    "BlockType",
    "ContextBlock",
    "QuestionBlock",
    "AnswerBlock",
    "FunctionBlock",
    "ReturnBlock",
    "ToolBlock",
    "ToolReturnBlock",
    "ReferenceChunk",
    "BLOCK_REGISTRY",
    "Context",
    "ContextManager",
    "DbContextManager",
    "MemoryContextManager",
    "ContextSerializationError",
    "BlockDeserializationWarning",
]
