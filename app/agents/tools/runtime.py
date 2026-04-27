"""
工具运行时上下文（ContextVar）

在 ReactRunner.run / run_stream 入口处由调用方 set，
工具函数内通过 get_current_session_id() / get_current_context_manager()
拿到当前会话 id 与 ContextManager，从而在工具内直接 append_block。

注意：ContextVar 与 asyncio task 的生命周期绑定，并发执行的多个 task 各自独立，
无需额外加锁。ReactRunner 在 finally 中 reset，防止异常路径下的状态泄漏。
"""

from contextvars import ContextVar, Token
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.agents.context.manager import ContextManager

_current_session_id: ContextVar[Optional[int]] = ContextVar(
    "current_session_id", default=None
)
_current_context_manager: ContextVar[Optional["ContextManager"]] = ContextVar(
    "current_context_manager", default=None
)


def set_current_runtime(
    session_id: int,
    context_manager: "ContextManager",
) -> tuple[Token, Token]:
    """
    设置当前运行时上下文，返回两个 Token，供 finally 中 reset。

    Returns:
        (session_id_token, context_manager_token)
    """
    t_sid = _current_session_id.set(session_id)
    t_cm = _current_context_manager.set(context_manager)
    return t_sid, t_cm


def reset_current_runtime(token_sid: Token, token_cm: Token) -> None:
    """还原运行时上下文至调用 set_current_runtime 前的状态"""
    _current_session_id.reset(token_sid)
    _current_context_manager.reset(token_cm)


def get_current_session_id() -> Optional[int]:
    return _current_session_id.get()


def get_current_context_manager() -> Optional["ContextManager"]:
    return _current_context_manager.get()
