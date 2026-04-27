"""
内存临时 ReinsAgent 工厂

创建使用 MemoryContextManager 的临时 ReinsAgent：
  - session 仅驻留内存（进程结束即释放）
  - 不走 SessionService / 数据库通路
  - 默认预置一个 session id = settings.memory_default_session_id（默认为 0）的空 session

工厂本身是通用的，与业务领域无关——它只负责把
LLM 适配器、向量存储和 MemoryContextManager 组装成一个 ReinsAgent。
system_prompt 与 collection_name 由调用方在调用 create() 前准备好传入。

典型场景：
  - 临时测评 / 试用对话
  - 无需持久化的一次性问答
  - 单元测试 / 调试
"""

import logging
import uuid
from typing import Optional

from app.agents.context import MemoryContextManager
from app.agents.harness_agent import HarnessAgent
from app.config import settings
from app.llm.base_adapter import BaseLLMAdapter
from app.knowledge.vector_store import IVectorStore

logger = logging.getLogger(__name__)


class MemoryCourseAgentFactory:
    """生产基于 MemoryContextManager 的临时 ReinsAgent"""

    def __init__(
        self,
        llm_adapter: BaseLLMAdapter,
        vector_store: IVectorStore,
        retrieval_top_k: Optional[int] = None,
        default_session_id: Optional[int] = None,
    ) -> None:
        """
        Args:
            llm_adapter:        LLM 适配器（所有产出的 Agent 共享）
            vector_store:       向量存储（所有产出的 Agent 共享）
            retrieval_top_k:    RAG 检索 top_k，默认取 settings.retrieval_top_k
            default_session_id: MemoryContextManager 的默认 session id，
                                默认取 settings.memory_default_session_id
        """
        self._llm = llm_adapter
        self._vector_store = vector_store
        self._retrieval_top_k = (
            settings.retrieval_top_k if retrieval_top_k is None else retrieval_top_k
        )
        self._default_session_id = (
            settings.memory_default_session_id
            if default_session_id is None
            else default_session_id
        )

    @property
    def default_session_id(self) -> int:
        """对外暴露默认 session id，方便调用方直接使用"""
        return self._default_session_id

    async def create_from(
        self,
        source: HarnessAgent,
        name: str,
        system_prompt: str,
    ) -> HarnessAgent:
        """
        基于已有 ReinsAgent 克隆出内存临时 Agent。

        复用源 Agent 的 collection_name（共享同一知识库），
        注入新的 system_prompt（例如题库元信息补全专用 prompt）。
        agent_id 自动生成为 "tmp_{source.agent_id}"，避免与原 Agent 冲突。

        Args:
            source:        被克隆的源 Agent
            name:          克隆 Agent 的显示名称
            system_prompt: 注入的专用 system prompt 字符串

        Returns:
            已 initialize() 完成的临时 ReinsAgent 实例
        """
        return await self.create(
            agent_id=f"tmp_{source.agent_id}",
            name=name,
            system_prompt=system_prompt,
            collection_name=source.collection_name,
        )

    async def create(
        self,
        agent_id: str,
        name: str,
        system_prompt: str,
        collection_name: str,
    ) -> HarnessAgent:
        """
        创建并初始化一个基于内存的通用临时 ReinsAgent。

        Args:
            agent_id:        Agent 唯一标识（用于注册与查找）
            name:            Agent 显示名称
            system_prompt:   已构建好的 system prompt 字符串，直接注入 Agent
            collection_name: 向量数据库中对应的 collection 名称

        Returns:
            已 initialize() 完成的 ReinsAgent 实例
        """
        context_manager = MemoryContextManager(
            default_session_id=self._default_session_id,
        )
        agent = HarnessAgent(
            agent_id=agent_id,
            name=name,
            system_prompt=system_prompt,
            llm_adapter=self._llm,
            vector_store=self._vector_store,
            context_manager=context_manager,
            collection_name=collection_name,
            retrieval_top_k=self._retrieval_top_k,
        )
        await agent.initialize()
        logger.debug(
            "MemoryCourseAgentFactory.create: agent_id=%s, default_session_id=%d",
            agent_id,
            self._default_session_id,
        )
        return agent

    async def create_from(
        self,
        source: HarnessAgent,
        name: str,
        system_prompt: str = "",
    ) -> HarnessAgent:
        """
        以现有 ReinsAgent 为模板，拷贝构造一个新的纯内存临时 ReinsAgent。

        字段来源策略：
          - llm_adapter / vector_store / collection_name / retrieval_top_k: 直接复用 source 的
          - context_manager: 新建 MemoryContextManager（独立上下文，默认 session id 取 factory 配置）
          - agent_id: 自动生成（uuid4），与 source 互相独立
          - name: 由调用方传入（必填）
          - system_prompt: 非空时覆盖，空字符串（默认值）时回退使用 source.system_prompt

        Args:
            source:        作为模板的 ReinsAgent 实例
            name:          新 Agent 的显示名称
            system_prompt: 新的 system prompt；空字符串表示沿用 source 的 system_prompt

        Returns:
            已 initialize() 完成的 ReinsAgent 实例
        """
        effective_prompt = system_prompt if system_prompt else source.system_prompt
        new_agent_id = str(uuid.uuid4())

        context_manager = MemoryContextManager(
            default_session_id=self._default_session_id,
        )
        agent = HarnessAgent(
            agent_id=new_agent_id,
            name=name,
            system_prompt=effective_prompt,
            llm_adapter=source.llm,
            vector_store=source.vector_store,
            context_manager=context_manager,
            collection_name=source.collection_name,
            retrieval_top_k=source.retrieval_top_k,
        )
        await agent.initialize()
        logger.debug(
            "MemoryCourseAgentFactory.create_from: source_agent_id=%s -> new_agent_id=%s, default_session_id=%d",
            source.agent_id,
            new_agent_id,
            self._default_session_id,
        )
        return agent
