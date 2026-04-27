"""
ReactRunner

编排 ReAct（Reasoning + Acting）循环：

  run()        同步版本：
    1. 以增强后的 system prompt（含工具声明 + skill 描述 + 输出协议）构建初始消息
    2. 循环（上限 max_iterations）：
         a. 从 ContextManager 取当前 messages + system prompt → LLM（同步）
         b. 解析 LLM 输出（ToolCallResult / AnswerResult）
         c. ToolCallResult → 写 ToolBlock → 调用工具 → 写 ToolReturnBlock → 继续
         d. AnswerResult   → 写 AnswerBlock → 退出
    3. 达到上限时写回退 AnswerBlock 并退出

  run_stream() 流式变体：
    - 工具迭代阶段与 run() 完全相同（同步 LLM 调用）
    - 工具迭代结束后，切换到 base_system_prompt（不含协议约束），
      使用流式 LLM 调用生成最终回答并逐 chunk yield
    - 完成后将 AnswerBlock 存入 self.last_answer_block

与 ReinsAgent 的分工：
  - ReinsAgent 负责 RAG 检索、QuestionBlock 写入（在 ReactRunner 调用前已由调用方决策）
  - ReactRunner 只负责循环本体（LLM 调用、block 追加、工具执行）
"""

import json
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.agents.context.blocks import (
    AnswerBlock,
    QuestionBlock,
    ReferenceChunk,
    ToolBlock,
    ToolReturnBlock,
)
from app.agents.context.manager import ContextManager
from app.agents.context.roles import BlockRole
from app.agents.react.parser import AnswerResult, ToolCallResult, parse_react_response
from app.agents.tools.registry import ToolRegistry
from app.agents.tools.runtime import reset_current_runtime, set_current_runtime
from app.config import settings
from app.llm.base_adapter import BaseLLMAdapter

logger = logging.getLogger(__name__)


class ReactRunner:
    """
    ReAct 循环执行器。

    生命周期：
      - 每次调用 run() 处理一轮用户提问（含完整的 ReAct 循环）
      - 不保存任何轮次间的状态，可复用
    """

    def __init__(
        self,
        llm_adapter: BaseLLMAdapter,
        context_manager: ContextManager,
        tool_registry: ToolRegistry,
        max_iterations: int = settings.react_max_iterations,
    ) -> None:
        self._llm = llm_adapter
        self._ctx = context_manager
        self._tools = tool_registry
        self._max_iterations = max_iterations
        # run_stream() 完成后存放最终 AnswerBlock，供外部读取
        self.last_answer_block: Optional[AnswerBlock] = None

    # ------------------------------------------------------------------
    # 公共接口
    # ------------------------------------------------------------------

    async def run(
        self,
        session_id: int,
        react_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        """
        执行 ReAct 循环，返回最终 AnswerBlock。

        Args:
            session_id:           会话 ID
            react_system_prompt:  已由 PromptTemplates.build_react_system_prompt 构建的 system prompt
            rag_chunks:           RAG 检索结果（用于第一轮用户消息的上下文拼接）
            references:           对应的 ReferenceChunk 列表（写入最终 AnswerBlock）

        Returns:
            写入 ContextManager 后的 AnswerBlock
        """
        logger.info(
            "ReactRunner.run: session=%d 开始 ReAct 循环，max_iterations=%d",
            session_id,
            self._max_iterations,
        )

        token_sid, token_cm = set_current_runtime(session_id, self._ctx)
        try:
            return await self._run_inner(session_id, react_system_prompt, rag_chunks, references)
        finally:
            reset_current_runtime(token_sid, token_cm)

    async def _run_inner(
        self,
        session_id: int,
        react_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        """run() 的内部实现，运行时上下文由调用方 set/reset。"""
        for iteration in range(self._max_iterations):
            logger.info(
                "ReactRunner.run: session=%d 第 %d / %d 次迭代",
                session_id,
                iteration + 1,
                self._max_iterations,
            )

            # 构建当前完整 messages（system + context history；第 0 次迭代含 RAG）
            messages = self._build_messages(session_id, react_system_prompt, rag_chunks, iteration)

            # 调用 LLM
            logger.debug(
                "ReactRunner.run: session=%d 发送 %d 条消息给 LLM", session_id, len(messages)
            )
            raw_response = await self._llm.chat(messages)
            logger.debug(
                "ReactRunner.run: session=%d LLM 原始响应前200字符: %r",
                session_id,
                raw_response[:200],
            )

            # 解析响应
            result = parse_react_response(raw_response)

            if isinstance(result, ToolCallResult):
                await self._handle_tool_call(
                    session_id=session_id,
                    result=result,
                    raw_response=raw_response,
                )
                # RAG chunks 仅第一轮注入，后续清空
                rag_chunks = []
                continue

            if isinstance(result, AnswerResult):
                return self._handle_answer(
                    session_id=session_id,
                    result=result,
                    references=references,
                )

        # 达到最大迭代次数，写回退 AnswerBlock
        logger.warning(
            "ReactRunner.run: session=%d 达到最大迭代次数 %d，写回退 AnswerBlock",
            session_id,
            self._max_iterations,
        )
        return self._write_answer_block(
            session_id=session_id,
            content=settings.react_max_iter_fallback_message,
            references=[],
        )

    async def run_stream(
        self,
        session_id: int,
        react_system_prompt: str,
        base_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AsyncGenerator[str, None]:
        """
        ReAct 流式变体：工具迭代阶段使用同步 LLM 接口，最终回答使用流式接口。

        Args:
            session_id:           会话 ID
            react_system_prompt:  含工具声明 + 协议约束的增强 system prompt（用于工具迭代）
            base_system_prompt:   原始课程 system prompt（用于最终流式回答，不含协议约束）
            rag_chunks:           RAG 检索结果（第一轮注入）
            references:           写入最终 AnswerBlock 的引用列表

        Yields:
            最终回答的文本 chunk

        Side effects:
            self.last_answer_block 在所有 chunk yield 完毕后写入最终 AnswerBlock
        """
        self.last_answer_block = None
        logger.info(
            "ReactRunner.run_stream: session=%d 开始，max_iterations=%d",
            session_id,
            self._max_iterations,
        )

        token_sid, token_cm = set_current_runtime(session_id, self._ctx)
        try:
            async for chunk in self._run_stream_inner(
                session_id=session_id,
                react_system_prompt=react_system_prompt,
                base_system_prompt=base_system_prompt,
                rag_chunks=rag_chunks,
                references=references,
            ):
                yield chunk
        finally:
            reset_current_runtime(token_sid, token_cm)

    async def _run_stream_inner(
        self,
        session_id: int,
        react_system_prompt: str,
        base_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
        references: List[ReferenceChunk],
    ) -> AsyncGenerator[str, None]:
        """run_stream() 的内部实现，运行时上下文由调用方 set/reset。"""
        # ── 工具迭代阶段（同步）──────────────────────────────────────────
        rag_chunks_current = rag_chunks
        for iteration in range(self._max_iterations):
            logger.info(
                "ReactRunner.run_stream: session=%d 工具迭代 %d / %d",
                session_id,
                iteration + 1,
                self._max_iterations,
            )
            messages = self._build_messages(
                session_id, react_system_prompt, rag_chunks_current, iteration
            )
            raw_response = await self._llm.chat(messages)
            logger.debug(
                "ReactRunner.run_stream: session=%d 同步 LLM 响应前200字符: %r",
                session_id,
                raw_response[:200],
            )
            result = parse_react_response(raw_response)

            if isinstance(result, ToolCallResult):
                await self._handle_tool_call(
                    session_id=session_id,
                    result=result,
                    raw_response=raw_response,
                )
                rag_chunks_current = []
                continue

            # AnswerResult：跳出工具迭代，进入流式最终回答阶段
            if isinstance(result, AnswerResult):
                logger.info(
                    "ReactRunner.run_stream: session=%d 工具迭代结束，转流式最终回答",
                    session_id,
                )
                break
        else:
            # 达到最大迭代次数
            logger.warning(
                "ReactRunner.run_stream: session=%d 达到最大迭代次数 %d，转流式最终回答",
                session_id,
                self._max_iterations,
            )

        # ── 流式最终回答阶段 ─────────────────────────────────────────────
        # 使用 base_system_prompt（不含协议约束），让 LLM 自由生成自然语言回答
        final_messages = self._build_final_messages(session_id, base_system_prompt, rag_chunks)
        logger.info(
            "ReactRunner.run_stream: session=%d 开始流式生成最终回答，messages=%d 条",
            session_id,
            len(final_messages),
        )

        answer_buffer: List[str] = []
        async for chunk in self._llm.chat_stream(final_messages):
            answer_buffer.append(chunk)
            yield chunk

        full_answer = "".join(answer_buffer).strip()
        logger.info(
            "ReactRunner.run_stream: session=%d 流式回答完成，总长度=%d",
            session_id,
            len(full_answer),
        )
        self.last_answer_block = self._write_answer_block(
            session_id=session_id,
            content=full_answer,
            references=references,
        )

    # ------------------------------------------------------------------
    # 内部：消息构建
    # ------------------------------------------------------------------

    def _build_messages(
        self,
        session_id: int,
        react_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
        iteration: int,
    ) -> List[Dict[str, str]]:
        """
        构建本轮 LLM 输入 messages。

        格式：[system] + context history（QuestionBlock / ToolBlock / ToolReturnBlock）

        第 0 次迭代时，context 中只有 QuestionBlock；rag_chunks 内容追加到 QuestionBlock
        内容后面（修改最后一条 user 消息），让 LLM 可以参考检索结果。
        后续迭代 rag_chunks 为空，context 中已有 ToolBlock + ToolReturnBlock，直接传入。
        """
        from app.utils.prompt_templates import PromptTemplates

        messages: List[Dict[str, str]] = [{"role": "system", "content": react_system_prompt}]
        history = self._ctx.get_context(session_id).to_llm_messages()
        messages.extend(history)

        # 第 0 次迭代且有 RAG 结果：将检索内容追加到最后一条 user 消息（即 QuestionBlock）
        if iteration == 0 and rag_chunks and messages:
            last = messages[-1]
            if last.get("role") == "user":
                rag_text = PromptTemplates._format_context(rag_chunks)
                messages[-1] = {
                    "role": "user",
                    "content": f"参考内容：\n{rag_text}\n\n{last['content']}",
                }

        return messages

    def _build_final_messages(
        self,
        session_id: int,
        base_system_prompt: str,
        rag_chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, str]]:
        """
        构建流式最终回答阶段的 LLM messages。

        格式：[system: base_system_prompt] + context history（含 QuestionBlock / ToolBlock / ToolReturnBlock）

        使用 base_system_prompt（不含工具声明与协议约束），让 LLM 基于所有工具执行结果
        以自然语言形式生成最终回答，无需再遵守 JSON 输出协议。
        """

        from app.utils.prompt_templates import PromptTemplates

        messages: List[Dict[str, str]] = [{"role": "system", "content": base_system_prompt}]
        history = self._ctx.get_context(session_id).to_llm_messages()
        messages.extend(history)
        if rag_chunks and messages and messages[-1].get("role") == "user":
            rag_text = PromptTemplates._format_context(rag_chunks)
            messages[-1] = {
                "role": "user",
                "content": f"参考内容：\n{rag_text}\n\n{messages[-1]['content']}",
            }
        return messages

    # ------------------------------------------------------------------
    # 内部：工具调用处理
    # ------------------------------------------------------------------

    async def _handle_tool_call(
        self,
        session_id: int,
        result: ToolCallResult,
        raw_response: str,
    ) -> None:
        """
        处理 LLM 的工具调用决定：
          1. 写 ToolBlock（LLM 的调用意图）
          2. 执行工具
          3. 写 ToolReturnBlock（执行结果）
        """
        logger.info(
            "ReactRunner._handle_tool_call: session=%d 调用工具 '%s'，参数=%s",
            session_id,
            result.name,
            result.arguments,
        )

        # 写 ToolBlock
        tool_def = self._tools.get(result.name)
        show_call_details = tool_def.show_call_details if tool_def else True
        tool_block = ToolBlock(
            role=BlockRole.ASSISTANT,
            content=raw_response,
            block_index=0,
            tool_name=result.name,
            arguments=result.arguments,
            tool_schema=tool_def.to_openai_schema() if tool_def else None,
            show_call_details=show_call_details,
        )
        self._ctx.append_block(session_id, tool_block)

        # 执行工具
        invoke_result = await self._tools.invoke(result.name, result.arguments)
        is_error = invoke_result.get("is_error", False)
        tool_result = invoke_result.get("result")

        logger.info(
            "ReactRunner._handle_tool_call: session=%d 工具 '%s' 执行%s，返回长度=%s",
            session_id,
            result.name,
            "失败" if is_error else "成功",
            len(str(tool_result)) if tool_result is not None else 0,
        )

        # 写 ToolReturnBlock
        result_content = f"[tool_result] {json.dumps(tool_result, ensure_ascii=False)}"
        return_block = ToolReturnBlock(
            role=BlockRole.USER,
            content=result_content,
            block_index=0,
            tool_name=result.name,
            call_block_id=tool_block.block_id,
            result=tool_result,
            is_error=is_error,
            show_call_details=show_call_details,
        )
        self._ctx.append_block(session_id, return_block)

    # ------------------------------------------------------------------
    # 内部：最终回答处理
    # ------------------------------------------------------------------

    def _handle_answer(
        self,
        session_id: int,
        result: AnswerResult,
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        """将 AnswerResult 写入 AnswerBlock 并返回"""
        logger.info(
            "ReactRunner._handle_answer: session=%d 写入最终 AnswerBlock，parse_failed=%s",
            session_id,
            result.parse_failed,
        )
        return self._write_answer_block(
            session_id=session_id,
            content=result.content,
            references=references,
        )

    def _write_answer_block(
        self,
        session_id: int,
        content: str,
        references: List[ReferenceChunk],
    ) -> AnswerBlock:
        a_block = AnswerBlock(
            role=BlockRole.ASSISTANT,
            content=content,
            block_index=0,
            reference=references,
        )
        self._ctx.append_block(session_id, a_block)
        return a_block
