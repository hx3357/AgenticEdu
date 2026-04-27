"""
ContextManager

抽象多 session 上下文管理器（以 session_id 为键的哈希式管理）。

两种内置实现：
  - DbContextManager      : 通过 SessionService 持久化到 SQLite
  - MemoryContextManager  : 仅在内存保存，用于临时 / 不持久化场景

职责 (对外公共接口):
  - 按 session_id 加载 / 重载 session 全量 blocks -> Context
  - 追加新 block 并持久化（或仅内存）
  - 回写 AnswerBlock 的 reference 字段
  - token 计数（简单字符估算，供后续压缩逻辑使用）
  - 压缩钩子 compress_if_needed()（暂留空）

两种实现共用同一接口，Agent 层按传入实例的类型决定存储方式。
"""

import logging
import warnings
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Dict, List, Set

from app.agents.context.blocks import AnswerBlock, ContextBlock, ReferenceChunk
from app.agents.context.context import Context
from app.agents.context.errors import BlockDeserializationWarning, ContextSerializationError
from app.config import settings

if TYPE_CHECKING:
    from app.services.session_service import SessionService

logger = logging.getLogger(__name__)


class ContextManager(ABC):
    """
    抽象多 session 上下文管理器。

    以 session_id 作为哈希键维护若干 Context 对象；
    子类决定背后存储是数据库 (DbContextManager) 还是纯内存 (MemoryContextManager)。
    """

    def __init__(self) -> None:
        # session_id -> Context：核心哈希表
        self._contexts: Dict[int, Context] = {}
        # 标记哪些 session 已执行过 hydrate（从持久层拉取），避免重复加载
        self._loaded: Set[int] = set()
        # session_id -> 反序列化警告列表
        self._warnings: Dict[int, List[str]] = {}

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------

    def _ensure_context(self, session_id: int) -> Context:
        """获取或创建指定 session 的 Context 对象（不触发 hydrate）"""
        ctx = self._contexts.get(session_id)
        if ctx is None:
            ctx = Context()
            self._contexts[session_id] = ctx
        return ctx

    # ------------------------------------------------------------------
    # 加载 / 持久化
    # ------------------------------------------------------------------

    def load(self, session_id: int) -> None:
        """
        从存储加载指定 session 的 context（幂等，多次调用只加载一次）。
        对于纯内存实现，_hydrate 是 no-op，仅确保 Context 对象存在。
        """
        if session_id in self._loaded:
            self._ensure_context(session_id)
            return

        ctx = self._ensure_context(session_id)
        # 清空警告，重新收集
        self._warnings[session_id] = []
        warns = self._hydrate(session_id, ctx)
        self._warnings[session_id] = warns

        self._loaded.add(session_id)
        logger.debug(
            "ContextManager.load session=%d: 加载 %d 个 blocks，%d 个警告",
            session_id,
            len(ctx),
            len(warns),
        )

    def reload(self, session_id: int) -> None:
        """强制重新加载（清空后重新 load）"""
        if session_id in self._contexts:
            self._contexts[session_id].clear()
        self._loaded.discard(session_id)
        self._warnings.pop(session_id, None)
        self.load(session_id)

    def flush_warnings(self, session_id: int) -> List[str]:
        """取走并清空反序列化警告列表（API 层用来附加到响应）"""
        w = self._warnings.get(session_id, [])[:]
        self._warnings[session_id] = []
        return w

    # ------------------------------------------------------------------
    # Block 追加
    # ------------------------------------------------------------------

    def append_block(self, session_id: int, block: ContextBlock) -> ContextBlock:
        """
        追加 block，分配 block_index，持久化（子类决定），加入内存 Context。
        返回已带 block_index 的 block 本身（方便调用方使用 block_id 等字段）。
        """
        self.load(session_id)
        self.compress_if_needed(session_id)

        block.block_index = self._next_block_index(session_id)
        try:
            self._persist_block(session_id, block)
        except ContextSerializationError:
            raise
        except Exception as exc:
            raise ContextSerializationError(f"写入 block {block.block_id} 失败: {exc}") from exc

        self._contexts[session_id].append(block)
        return block

    # ------------------------------------------------------------------
    # Reference 回写
    # ------------------------------------------------------------------

    def update_answer_reference(
        self,
        session_id: int,
        block_id: str,
        reference: List[ReferenceChunk],
    ) -> None:
        """
        在 AnswerBlock 生成完毕后回写 reference 字段（持久层 + 内存）。
        若 reference 为空则跳过。
        """
        if not reference:
            return

        ctx = self._contexts.get(session_id)
        if ctx is None:
            logger.warning(
                "update_answer_reference: session=%s 未加载，无法回写 reference",
                session_id,
            )
            return

        block = ctx.get_by_id(block_id)
        if block is None or not isinstance(block, AnswerBlock):
            logger.warning(
                "update_answer_reference: block_id=%s 未找到或非 AnswerBlock",
                block_id,
            )
            return

        block.reference = reference
        try:
            self._persist_reference(session_id, block)
        except Exception as exc:
            logger.warning("update_answer_reference: 持久化更新失败: %s", exc)

    # ------------------------------------------------------------------
    # LLM 消息构建
    # ------------------------------------------------------------------

    def to_llm_messages(self, session_id: int):
        """委托给 Context，返回适合 LLM API 的 messages 列表"""
        self.load(session_id)
        return self._contexts[session_id].to_llm_messages()

    def get_context(self, session_id: int) -> Context:
        """获取指定 session 的 Context 对象"""
        self.load(session_id)
        return self._contexts[session_id]

    # ------------------------------------------------------------------
    # Token 统计（简单字符估算）
    # ------------------------------------------------------------------

    def estimate_tokens(self, session_id: int) -> int:
        """粗略估算指定 session 当前 context 总 token 数（以字符数 / 4 估算）"""
        ctx = self._contexts.get(session_id)
        if ctx is None:
            return 0
        total_chars = sum(len(b.content) for b in ctx)
        return total_chars // 4

    def is_over_budget(self, session_id: int) -> bool:
        return self.estimate_tokens(session_id) > settings.context_token_budget

    # ------------------------------------------------------------------
    # 压缩钩子（留空，供后续实现）
    # ------------------------------------------------------------------

    def compress_if_needed(self, session_id: int) -> None:
        """
        若 context 超出 token 预算或 block 数量上限，执行压缩策略。
        当前为空实现，后续可接入摘要/截断等策略。
        """
        pass

    # ------------------------------------------------------------------
    # 重置
    # ------------------------------------------------------------------

    def clear(self, session_id: int) -> None:
        """清空 context（内存 + 持久层）"""
        self._clear_persisted(session_id)
        if session_id in self._contexts:
            self._contexts[session_id].clear()
        self._loaded.add(session_id)

    def to_response_blocks(self, session_id: int):
        """用于 API 返回：context 序列化为 list[dict]"""
        self.load(session_id)
        return self._contexts[session_id].to_response_blocks()

    # ------------------------------------------------------------------
    # 子类必须/可选覆写的底层接口
    # ------------------------------------------------------------------

    def _hydrate(self, session_id: int, context: Context) -> List[str]:
        """
        从持久层读取 session 的 blocks 填充到 context 中，并返回反序列化警告列表。
        默认实现：no-op（纯内存场景无需拉取任何数据）。
        """
        return []

    @abstractmethod
    def _next_block_index(self, session_id: int) -> int:
        """下一个可用 block_index（由子类决定如何计算 / 预留）"""
        ...

    @abstractmethod
    def _persist_block(self, session_id: int, block: ContextBlock) -> None:
        """将 block 落盘/入库（内存实现可直接 pass）"""
        ...

    @abstractmethod
    def _persist_reference(self, session_id: int, block: AnswerBlock) -> None:
        """回写 AnswerBlock reference 到持久层（内存实现可直接 pass）"""
        ...

    @abstractmethod
    def _clear_persisted(self, session_id: int) -> None:
        """清空持久层中该 session 的 blocks（内存实现可直接 pass）"""
        ...


# =====================================================================
# DbContextManager: 经由 SessionService 持久化到数据库
# =====================================================================


class DbContextManager(ContextManager):
    """
    持久化到 SQLite（经由 SessionService）的 ContextManager 实现。
    Agent 可持有单例，根据 session_id 访问对应 session 的 Context。
    """

    def __init__(self, session_service: "SessionService") -> None:
        super().__init__()
        self._svc = session_service

    # ------------------------------------------------------------------
    # Hydrate: 从数据库拉取
    # ------------------------------------------------------------------

    def _hydrate(self, session_id: int, context: Context) -> List[str]:
        warns: List[str] = []
        rows = self._svc.list_blocks(session_id)
        for row in rows:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", BlockDeserializationWarning)
                block = ContextBlock.from_row(dict(row))
            for w in caught:
                msg = str(w.message)
                warns.append(msg)
                logger.warning("[DbContextManager] 反序列化警告: %s", msg)
            context.append(block)
        return warns

    # ------------------------------------------------------------------
    # 底层落盘
    # ------------------------------------------------------------------

    def _next_block_index(self, session_id: int) -> int:
        return self._svc.next_block_index(session_id)

    def _persist_block(self, session_id: int, block: ContextBlock) -> None:
        row = block.to_row()
        self._svc.insert_block(session_id, row)

    def _persist_reference(self, session_id: int, block: AnswerBlock) -> None:
        self._svc.update_block_payload(session_id, block.block_id, block._payload())

    def _clear_persisted(self, session_id: int) -> None:
        self._svc.clear_blocks(session_id)


# =====================================================================
# MemoryContextManager: 纯内存哈希表实现
# =====================================================================


class MemoryContextManager(ContextManager):
    """
    纯内存 ContextManager。
    不经过 SessionService 通路，所有 session / blocks 存活于进程内，
    通过 self._contexts 这个哈希表按 session_id 快速查找。

    默认会预先创建一个空的 session（id 由 default_session_id 指定，
    配置项为 settings.memory_default_session_id，默认 0），
    方便临时 Agent 直接使用而无需再显式创建 session。
    """

    def __init__(
        self,
        default_session_id: int = None,  # None -> 取配置 settings.memory_default_session_id
    ) -> None:
        super().__init__()
        self._default_session_id = (
            settings.memory_default_session_id
            if default_session_id is None
            else default_session_id
        )
        # 预先创建默认 session（空 Context，已标记为 loaded）
        self.load(self._default_session_id)

    @property
    def default_session_id(self) -> int:
        return self._default_session_id

    # ------------------------------------------------------------------
    # 内存实现：无需 hydrate
    # ------------------------------------------------------------------

    # _hydrate 继承默认 no-op 即可

    def _next_block_index(self, session_id: int) -> int:
        ctx = self._contexts.get(session_id)
        if ctx is None or len(ctx) == 0:
            return 0
        # 直接按已有 blocks 的最大 index 顺延
        return max(b.block_index for b in ctx) + 1

    def _persist_block(self, session_id: int, block: ContextBlock) -> None:
        # 纯内存：无需持久化操作
        return None

    def _persist_reference(self, session_id: int, block: AnswerBlock) -> None:
        # 纯内存：reference 已在对象上直接修改，无需额外动作
        return None

    def _clear_persisted(self, session_id: int) -> None:
        # 纯内存：无持久层可清
        return None
