"""
Agent 基类定义
"""

from abc import ABC, abstractmethod
from typing import AsyncGenerator, Optional, List, Tuple, Dict, Any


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
    async def answer(
        self, 
        question: str, 
        history: Optional[List[Tuple[str, str]]] = None
    ) -> Dict[str, Any]:
        """
        回答问题
        
        Args:
            question: 用户问题
            history: 对话历史 [(role, content), ...]
        
        Returns:
            {
                "answer": str,
                "sources": List[str],
                ...
            }
        """
        pass
    
    @abstractmethod
    async def answer_stream(
        self, 
        question: str, 
        history: Optional[List[Tuple[str, str]]] = None
    ) -> AsyncGenerator[str, None]:
        """
        流式回答问题
        
        Args:
            question: 用户问题
            history: 对话历史
        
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

