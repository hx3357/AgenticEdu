"""
Agent 基类定义
"""

from abc import ABC, abstractmethod
from typing import AsyncGenerator, Dict, Any, List

from app.agents.context.blocks import AnswerBlock


class BaseAgent(ABC):
    """Agent抽象基类"""
    
    def __init__(self, agent_id: str, name: str):
        self.agent_id = agent_id
        self.name = name
        self._initialized = False
    
    @abstractmethod
    async def initialize(self) -> None:
        """初始化Agent"""
        pass
    
    @abstractmethod
    async def ask(
        self,
        session_id: int,
        question: str,
    ) -> AnswerBlock:
        """
        同步问答（非流式）。
        负责：加载 context → RAG 检索 → LLM 生成 → 写入 QuestionBlock + AnswerBlock（含 reference）。

        Args:
            session_id: 数据库 session id（整数主键）
            question:   用户提问文本

        Returns:
            已持久化的 AnswerBlock（含 reference）
        """
        pass
    
    @abstractmethod
    async def ask_stream(
        self,
        session_id: int,
        question: str,
    ) -> AsyncGenerator[str, None]:
        """
        流式问答。
        Generator 逐 chunk yield 文本；全部 chunk 完成后，外部调用方
        通过 agent.last_stream_answer_block 取得完整 AnswerBlock。

        Args:
            session_id: 数据库 session id（整数主键）
            question:   用户提问文本

        Yields:
            回答的文本片段
        """
        pass
    
    @abstractmethod
    async def add_documents(self, documents: List[Dict[str, Any]]) -> int:
        """
        添加文档到知识库

        Args:
            documents: 文档列表 [{"content": str, "metadata": dict}, ...]

        Returns:
            添加的文档块数量
        """
        pass
    
    @abstractmethod
    async def clear_knowledge_base(self) -> None:
        """清空知识库"""
        pass
    
    @property
    def is_initialized(self) -> bool:
        """是否已初始化"""
        return self._initialized
    
    async def shutdown(self) -> None:
        """关闭Agent，释放资源"""
        self._initialized = False
