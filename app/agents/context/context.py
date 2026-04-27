"""
Context 容器

维护一个有序的 ContextBlock 列表，提供:
  - append(block)            追加 block
  - iter()                   正序迭代
  - to_llm_messages()        转换为 LLM API 所需的 messages 列表（过滤辅助 block）
  - build_llm_prompt()       构建完整 LLM messages（system + 历史 + 当前问题，支持 RAG）
  - serialize()              全量序列化为 list[dict]（to_row 格式）
  - clear()                  清空
"""

from typing import Any, Dict, Iterator, List, Optional

from app.agents.context.block_types import BlockType
from app.agents.context.blocks import ContextBlock, ReturnBlock


class Context:
    """有序 ContextBlock 序列"""

    def __init__(self) -> None:
        self._blocks: List[ContextBlock] = []

    # ------------------------------------------------------------------
    # 基本操作
    # ------------------------------------------------------------------

    def append(self, block: ContextBlock) -> None:
        """追加一个 block，block_index 由外部（ContextManager）在插入前赋值"""
        self._blocks.append(block)

    def clear(self) -> None:
        self._blocks.clear()

    def __len__(self) -> int:
        return len(self._blocks)

    def __iter__(self) -> Iterator[ContextBlock]:
        return iter(self._blocks)

    def get_by_id(self, block_id: str) -> Optional[ContextBlock]:
        for b in self._blocks:
            if b.block_id == block_id:
                return b
        return None

    # ------------------------------------------------------------------
    # LLM 消息转换
    # ------------------------------------------------------------------

    def to_llm_messages(self) -> List[Dict[str, str]]:
        """
        转换为 LLM API messages 格式。
        规则：
        - FUNCTION block 始终跳过（题目正文等仅供前端展示，不进入 LLM 上下文）。
        - RETURN block 默认跳过；当 block.visible_to_llm=True 时参与（用于作答批改 prompt）。
        - 其余 block 按 to_llm_message() 转换。
        """
        messages = []
        for block in self._blocks:
            if block.block_type == BlockType.FUNCTION:
                continue
            if block.block_type == BlockType.RETURN:
                if not isinstance(block, ReturnBlock) or not block.visible_to_llm:
                    continue
            messages.append(block.to_llm_message())
        return messages

    def build_llm_prompt(
        self,
        system_prompt: str,
        current_question: str,
        rag_chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, str]]:
        """
        基于当前 Context 构建完整的 LLM messages 列表。

        流程：
          1. 首条插入 system prompt
          2. 插入 context 历史（跳过 FUNCTION block）
          3. 追加当前用户提问：
             - rag_chunks 非空：拼接"参考内容"前缀（build_retrieval_user_prompt）
             - rag_chunks 为空：仅输出"用户问题：{question}"，不携带参考内容块
        """
        # 延迟导入，避免循环依赖
        from app.utils.prompt_templates import PromptTemplates

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt}
        ]
        messages.extend(self.to_llm_messages())

        if rag_chunks:
            user_content = PromptTemplates.build_retrieval_user_prompt(
                question=current_question, context=rag_chunks
            )
        else:
            user_content = f"用户问题：{current_question}"

        messages.append({"role": "user", "content": user_content})
        return messages

    # ------------------------------------------------------------------
    # 序列化 / 反序列化
    # ------------------------------------------------------------------

    def serialize(self) -> List[Dict]:
        """全量序列化为 list[row dict]，可供批量写入数据库"""
        return [b.to_row() for b in self._blocks]

    def to_response_blocks(self) -> List[Dict]:
        """序列化为 API 响应格式（含 payload 展开）"""
        return [b.to_dict() for b in self._blocks]
