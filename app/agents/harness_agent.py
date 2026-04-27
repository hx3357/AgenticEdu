import logging
from typing import AsyncGenerator, Dict, Any, List, Optional

from app.agents.base_agent import BaseAgent
from app.agents.context import (
    AnswerBlock,
    BlockRole,
    ContextManager,
    QuestionBlock,
    ReferenceChunk,
)
from app.agents.react.runner import ReactRunner
from app.agents.skills.registry import SkillRegistry
from app.agents.tools.registry import ToolRegistry
from app.config import settings
from app.llm.base_adapter import BaseLLMAdapter
from app.knowledge.vector_store import IVectorStore
from app.utils.prompt_templates import PromptTemplates

logger = logging.getLogger(__name__)


class HarnessAgent(BaseAgent):
    """通用 RAG Agent"""

    def __init__(
        self,
        agent_id: str,
        name: str,
        system_prompt: str,
        llm_adapter: BaseLLMAdapter,
        vector_store: IVectorStore,
        context_manager: ContextManager,
        collection_name: str,
        retrieval_top_k: int = settings.retrieval_top_k,
        tool_registry: Optional[ToolRegistry] = None,
        skill_registry: Optional[SkillRegistry] = None,
        react_max_iterations: int = settings.react_max_iterations,
    ):
        super().__init__(agent_id=agent_id, name=name)
        self.system_prompt = system_prompt
        self.llm = llm_adapter
        self.vector_store = vector_store
        # 依赖注入：ContextManager 抽象，DB/内存由传入的具体类型决定
        self._context_manager = context_manager
        self.retrieval_top_k = retrieval_top_k
        self.collection_name = collection_name

        # 工具 / skill 注册表（为 None 时构造空实例，保证内部逻辑安全）
        self._tool_registry: ToolRegistry = tool_registry if tool_registry is not None else ToolRegistry()
        self._skill_registry: SkillRegistry = skill_registry if skill_registry is not None else SkillRegistry()
        self._react_max_iterations = react_max_iterations

        # 流式生成完成后的最后一个 AnswerBlock，供外部读取
        self.last_stream_answer_block: Optional[AnswerBlock] = None

    async def initialize(self) -> None:
        """初始化Agent"""
        # 确保向量数据库 collection 存在
        await self.vector_store.ensure_collection(self.collection_name)
        self._initialized = True

    @property
    def context_manager(self) -> ContextManager:
        """对外暴露 ContextManager（路由层需要访问以读写上下文）"""
        return self._context_manager

    # ------------------------------------------------------------------
    # 核心问答接口
    # ------------------------------------------------------------------

    async def ask(
        self,
        session_id: int,
        question: str,
        react: bool = False,
    ) -> AnswerBlock:
        """
        同步问答。

        Args:
            session_id: 数据库 session id
            question:   用户提问文本
            react:      是否开启 ReAct 循环（默认 False）
                        - False: 纯 RAG 问答，system prompt 不含任何工具/skill 声明
                        - True:  启动 ReAct 循环，system prompt 注入工具声明 + 协议

        Returns:
            已持久化的 AnswerBlock
        """
        mgr = self._context_manager
        mgr.load(session_id)

        # 1. RAG 检索
        rag_chunks = await self._retrieve_context(question)
        references = self._build_references(rag_chunks)

        # 2. 写入 QuestionBlock（两条路径均需要）
        q_block = QuestionBlock(
            role=BlockRole.USER,
            content=question,
            block_index=0,
        )
        mgr.append_block(session_id, q_block)

        if react:
            return await self._ask_react(
                session_id=session_id,
                rag_chunks=rag_chunks,
                references=references,
            )
        else:
            return await self._ask_plain(
                session_id=session_id,
                question=question,
                rag_chunks=rag_chunks,
                references=references,
            )

    async def _ask_plain(
        self,
        session_id: int,
        question: str,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        """
        纯 RAG 问答路径（react=False）。
        system prompt 不含任何工具/skill/协议声明，确保 LLM 不返回 tool block。

        QuestionBlock 已由 ask() 写入 context，此处从 context history 组装 messages，
        并将 RAG 结果附加到最后一条 user 消息（即 QuestionBlock 的内容）。
        """
        mgr = self._context_manager

        # system prompt + context 历史（含已写入的 QuestionBlock）
        messages: List[Dict[str, Any]] = [{"role": "system", "content": self.system_prompt}]
        history = mgr.get_context(session_id).to_llm_messages()
        messages.extend(history)

        # 将 RAG 内容追加到最后一条 user 消息（QuestionBlock）
        if rag_chunks and messages and messages[-1].get("role") == "user":
            rag_text = PromptTemplates._format_context(rag_chunks)
            messages[-1] = {
                "role": "user",
                "content": f"参考内容：\n{rag_text}\n\n用户问题：{question}",
            }

        answer_text = await self.llm.chat(messages)

        a_block = AnswerBlock(
            role=BlockRole.ASSISTANT,
            content=answer_text,
            block_index=0,
            reference=references,
        )
        mgr.append_block(session_id, a_block)
        return a_block

    async def _ask_react(
        self,
        session_id: int,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        """
        ReAct 循环路径（react=True）。
        构建含工具声明 + skill 描述 + 输出协议的增强 system prompt，委托 ReactRunner。
        """
        react_system_prompt = PromptTemplates.build_react_system_prompt(
            base_system_prompt=self.system_prompt,
            tool_schemas=self._tool_registry.to_openai_schemas(),
            skill_descriptions=self._skill_registry.list_descriptions(),
        )
        logger.info(
            "ReinsAgent._ask_react: session=%d，注册工具数=%d，skill数=%d",
            session_id,
            len(self._tool_registry.list()),
            len(self._skill_registry.list()),
        )

        runner = ReactRunner(
            llm_adapter=self.llm,
            context_manager=self._context_manager,
            tool_registry=self._tool_registry,
            max_iterations=self._react_max_iterations,
        )
        return await runner.run(
            session_id=session_id,
            react_system_prompt=react_system_prompt,
            rag_chunks=rag_chunks,
            references=references,
        )

    # ------------------------------------------------------------------
    # 工具 / Skill 便利注册接口
    # ------------------------------------------------------------------

    def register_tool(self, tool_instance) -> None:
        """代理至 ToolRegistry.register，方便在 Agent 上直接注册工具"""
        self._tool_registry.register(tool_instance)

    def register_skill(self, skill_instance) -> None:
        """代理至 SkillRegistry.register，方便在 Agent 上直接注册 skill"""
        self._skill_registry.register(skill_instance)

    @property
    def tool_registry(self) -> ToolRegistry:
        """对外暴露 ToolRegistry，便于外部直接使用装饰器注册"""
        return self._tool_registry

    @property
    def skill_registry(self) -> SkillRegistry:
        """对外暴露 SkillRegistry，便于外部直接操作"""
        return self._skill_registry

    async def ask_stream(
        self,
        session_id: int,
        question: str,
        react: bool = False,
        append_user_question_block: bool = True,
    ) -> AsyncGenerator[str, None]:
        """
        流式问答。

        Args:
            session_id:                 数据库 session id
            question:                   用户提问文本（react=False 时作为展示内容；
                                        react=True 且 append_user_question_block=False 时
                                        仅作 RAG 查询串，不写 QuestionBlock）
            react:                      是否开启 ReAct 循环（默认 False）
                                        - False: 纯 RAG 流式问答（与原有行为完全一致）
                                        - True:  工具迭代使用同步 LLM 接口，仅最终回答使用流式接口
            append_user_question_block: 是否追加 QuestionBlock（默认 True）。
                                        设为 False 用于"作答续轮"场景：作答 ReturnBlock 已由
                                        调用方写入，不需要再追加用户问题 block。

        Yields:
            最终回答的文本 chunk（react=True 时仅 yield 最终流式回答部分）

        Side effects:
            完成后 self.last_stream_answer_block 存放完整 AnswerBlock
        """
        mgr = self._context_manager
        mgr.load(session_id)

        # 1. RAG 检索（question 作为查询串，无论是否写入 QuestionBlock）
        rag_chunks = await self._retrieve_context(question)

        if react:
            # react 路径：按需写 QuestionBlock，再工具迭代，最后流式最终回答
            if append_user_question_block:
                q_block = QuestionBlock(
                    role=BlockRole.USER,
                    content=question,
                    block_index=0,
                )
                mgr.append_block(session_id, q_block)

            async for chunk in self._ask_stream_react(session_id, rag_chunks):
                yield chunk
        else:
            # 非 react 路径：与原有行为保持一致
            # 先构建 messages（context 中还没有 QuestionBlock），再写入 QuestionBlock
            messages = mgr.get_context(session_id).build_llm_prompt(
                system_prompt=self.system_prompt,
                current_question=question,
                rag_chunks=rag_chunks,
            )

            logger.info(f"messages: {messages}")

            if append_user_question_block:
                q_block = QuestionBlock(
                    role=BlockRole.USER,
                    content=question,
                    block_index=0,
                )
                mgr.append_block(session_id, q_block)

            answer_buffer: List[str] = []
            async for chunk in self.llm.chat_stream(messages):
                answer_buffer.append(chunk)
                yield chunk

            full_answer = "".join(answer_buffer).strip()
            references = self._build_references(rag_chunks)
            a_block = AnswerBlock(
                role=BlockRole.ASSISTANT,
                content=full_answer,
                block_index=0,
                reference=references,
            )
            mgr.append_block(session_id, a_block)
            self.last_stream_answer_block = a_block

    async def _ask_stream_react(
        self,
        session_id: int,
        rag_chunks: List[Dict[str, Any]],
    ) -> AsyncGenerator[str, None]:
        """
        ReAct 流式路径：工具迭代同步执行，最终回答流式生成。

        QuestionBlock 由调用方（ask_stream）在此方法调用前写入。
        完成后将 runner.last_answer_block 同步到 self.last_stream_answer_block。
        """
        references = self._build_references(rag_chunks)
        react_system_prompt = PromptTemplates.build_react_system_prompt(
            base_system_prompt=self.system_prompt,
            tool_schemas=self._tool_registry.to_openai_schemas(),
            skill_descriptions=self._skill_registry.list_descriptions(),
        )
        logger.info(
            "ReinsAgent._ask_stream_react: session=%d，注册工具数=%d，skill数=%d",
            session_id,
            len(self._tool_registry.list()),
            len(self._skill_registry.list()),
        )

        runner = ReactRunner(
            llm_adapter=self.llm,
            context_manager=self._context_manager,
            tool_registry=self._tool_registry,
            max_iterations=self._react_max_iterations,
        )

        async for chunk in runner.run_stream(
            session_id=session_id,
            react_system_prompt=react_system_prompt,
            base_system_prompt=self.system_prompt,
            rag_chunks=rag_chunks,
            references=references,
        ):
            yield chunk

        # 所有 chunk yield 完毕后，runner.last_answer_block 已写入
        self.last_stream_answer_block = runner.last_answer_block

    # ------------------------------------------------------------------
    # 知识库管理
    # ------------------------------------------------------------------

    async def add_documents(self, documents: List[Dict[str, Any]]) -> int:
        """添加文档到知识库"""
        if not documents:
            return 0
        count = await self.vector_store.add_documents(
            collection_name=self.collection_name,
            documents=documents,
        )
        return count

    async def clear_knowledge_base(self) -> None:
        """清空知识库"""
        await self.vector_store.delete_collection(self.collection_name)
        await self.vector_store.ensure_collection(self.collection_name)

    async def delete_material_from_knowledge_base(self, source_name: str) -> None:
        """从知识库中删除指定教材（按 metadata["source"] 过滤）的所有分块"""
        await self.vector_store.delete_documents_by_source(self.collection_name, source_name)

    async def get_document_count(self) -> int:
        """获取文档数量"""
        return await self.vector_store.get_document_count(self.collection_name)

    # ------------------------------------------------------------------
    # 内部工具方法
    # ------------------------------------------------------------------

    async def _retrieve_context(self, query: str) -> List[Dict[str, Any]]:
        """RAG 检索，自动剔除相似度低于 retrieval_relevance_threshold 的无关结果"""
        results = await self.vector_store.search(
            collection_name=self.collection_name,
            query=query,
            top_k=self.retrieval_top_k,
        )
        threshold = settings.retrieval_relevance_threshold
        filtered = [doc for doc in results if float(doc.get("score", 0.0)) >= threshold]
        if len(filtered) < len(results):
            logger.debug(
                "_retrieve_context: 剔除 %d 条低相关结果（阈值=%.2f），剩余 %d 条",
                len(results) - len(filtered),
                threshold,
                len(filtered),
            )
        return filtered

    def _build_references(self, rag_chunks: List[Dict[str, Any]]) -> List[ReferenceChunk]:
        """把 RAG chunks 转换为 ReferenceChunk 列表（最多保留 answer_reference_max 条）"""
        refs: List[ReferenceChunk] = []
        for i, doc in enumerate(rag_chunks[: settings.answer_reference_max], start=1):
            metadata = doc.get("metadata", {})
            refs.append(
                ReferenceChunk(
                    id=i,
                    content=doc.get("content", ""),
                    source=str(metadata.get("source", "")),
                    page=str(metadata.get("page", "")),
                    score=float(doc.get("score", 0.0)),
                )
            )
        return refs

    async def shutdown(self) -> None:
        """关闭Agent"""
        await super().shutdown()
