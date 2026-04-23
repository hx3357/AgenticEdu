"""
课程Agent实现
每个课程对应一个Agent实例，使用该课程的教材知识库
"""

from typing import AsyncGenerator, Optional, List, Tuple, Dict, Any

from app.agents.base_agent import BaseAgent
from app.llm.base_adapter import BaseLLMAdapter
from app.knowledge.vector_store import IVectorStore
from app.utils.prompt_templates import PromptTemplates


VECTOR_COLLECTION_COURSE_PREFIX = "course_"


class CourseAgent(BaseAgent):
    """课程专属Agent"""
    
    def __init__(
        self, 
        course_id: str, 
        course_name: str,
        course_description: str,
        llm_adapter: BaseLLMAdapter,
        vector_store: IVectorStore,
        retrieval_top_k: int = 5
    ):
        super().__init__(agent_id=course_id, name=course_name)
        self.course_id = course_id
        self.course_name = course_name
        self.course_description = course_description
        self.llm = llm_adapter
        self.vector_store = vector_store
        self.retrieval_top_k = retrieval_top_k
        self.collection_name = f"{VECTOR_COLLECTION_COURSE_PREFIX}{course_id}"
    
    async def initialize(self) -> None:
        """初始化Agent"""
        # 确保向量数据库collection存在
        await self.vector_store.ensure_collection(self.collection_name)
        self._initialized = True
    
    async def answer(
        self, 
        question: str, 
        history: Optional[List[Tuple[str, str]]] = None,
        history_messages: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        回答问题（非流式）
        
        流程：
        1. 检索相关文档
        2. 构建Prompt
        3. 调用LLM生成答案
        """
        # 1. 检索相关文档
        relevant_docs = await self._retrieve_context(question)
        
        # 2. 构建结构化消息并调用LLM
        if history_messages is None and history:
            history_messages = [{"role": r, "content": c} for r, c in history]

        messages = PromptTemplates.build_chat_messages(
            question=question,
            context=relevant_docs,
            course_description=self.course_description,
            history_messages=history_messages,
        )

        # 3. 调用LLM
        # TODO: Tweak prompt, temperature, etc.
        answer = await self.llm.chat(messages)
        
        # 4. 提取来源信息
        sources = self._extract_sources(relevant_docs)
        
        return {
            "answer": answer,
            "sources": sources,
            "context_count": len(relevant_docs)
        }
    
    async def answer_stream(
        self, 
        question: str, 
        history: Optional[List[Tuple[str, str]]] = None,
        history_messages: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncGenerator[str, None]:
        """流式回答问题"""
        # 1. 检索相关文档
        relevant_docs = await self._retrieve_context(question)
        
        # 2. 构建结构化消息并流式调用
        if history_messages is None and history:
            history_messages = [{"role": r, "content": c} for r, c in history]
        messages = PromptTemplates.build_chat_messages(
            question=question,
            context=relevant_docs,
            course_description=self.course_description,
            history_messages=history_messages,
        )

        # 3. 流式调用LLM
        async for chunk in self.llm.chat_stream(messages):
            yield chunk
    
    async def add_documents(self, documents: List[Dict[str, Any]]) -> int:
        """添加文档到知识库"""
        if not documents:
            return 0
        
        # 添加到向量存储
        count = await self.vector_store.add_documents(
            collection_name=self.collection_name,
            documents=documents
        )
        
        return count
    
    async def clear_knowledge_base(self) -> None:
        """清空知识库"""
        await self.vector_store.delete_collection(self.collection_name)
        await self.vector_store.ensure_collection(self.collection_name)
    
    async def get_document_count(self) -> int:
        """获取文档数量"""
        return await self.vector_store.get_document_count(self.collection_name)
    
    async def _retrieve_context(self, query: str) -> List[Dict[str, Any]]:
        """
        检索相关文档
        
        Args:
            query: 查询文本
        
        Returns:
            相关文档列表
        """
        results = await self.vector_store.search(
            collection_name=self.collection_name,
            query=query,
            top_k=self.retrieval_top_k
        )
        return results
    
    def _extract_sources(self, docs: List[Dict[str, Any]]) -> List[str]:
        """从文档中提取来源信息"""
        sources = []
        for doc in docs:
            metadata = doc.get("metadata", {})
            source = metadata.get("source", "")
            page = metadata.get("page", "")
            if source:
                source_str = f"{source}"
                if page:
                    source_str += f" (第{page}页)"
                if source_str not in sources:
                    sources.append(source_str)
        return sources
    
    async def shutdown(self) -> None:
        """关闭Agent"""
        await super().shutdown()

