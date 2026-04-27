"""
WebSocket 路由 - 支持流式输出

消息类型（客户端 -> 服务端）：
  chat         : 普通聊天（默认，兼容旧客户端）
  quiz_submit  : 用户提交答题结果
  quiz_abandon : 用户放弃作答
"""

import asyncio
import contextlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agents.context.blocks import FunctionBlock, ReturnBlock
from app.agents.context.block_types import BlockType
from app.agents.context.roles import BlockRole
from app.agents.tools.builtin import build_quiz_llm_prompt
from app.config import settings
from app.knowledge.questionbank.question_bank_service import question_bank_service
from app.services.auth_service import auth_service
from app.services.course_service import course_service
from app.services.session_service import session_service
from app.agents.context.errors import ContextSerializationError

router = APIRouter(tags=["WebSocket"])


class ConnectionManager:
    """WebSocket连接管理器"""

    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, client_id: str):
        """建立连接"""
        await websocket.accept()
        self.active_connections[client_id] = websocket

    def disconnect(self, client_id: str):
        """断开连接"""
        if client_id in self.active_connections:
            del self.active_connections[client_id]

    async def send_message(self, client_id: str, message: dict):
        """发送消息给指定客户端"""
        if client_id in self.active_connections:
            await self.active_connections[client_id].send_json(message)

    async def broadcast(self, message: dict):
        """广播消息给所有客户端"""
        for connection in self.active_connections.values():
            await connection.send_json(message)


# 全局连接管理器
manager = ConnectionManager()


@router.websocket("/chat/{client_id}")
async def websocket_chat(websocket: WebSocket, client_id: str):
    """
    WebSocket 聊天接口 - 支持流式输出与出题交互

    客户端消息格式（按 type 字段分发，缺省视为 chat）：

    普通聊天：
      {"type": "chat", "token": "...", "course_id": "...", "session_id": "...", "question": "..."}
      （兼容旧格式：直接包含 question 字段，无需 type 字段）

    提交答题：
      {"type": "quiz_submit", "token": "...", "course_id": "...", "session_id": "...",
       "quiz_block_id": "...", "answers": [{"question_id": "...", "user_answer": "..."}, ...]}

    放弃作答：
      {"type": "quiz_abandon", "token": "...", "course_id": "...", "session_id": "...",
       "quiz_block_id": "..."}

    服务端响应（均为 JSON）：
      chunk    -> {"type": "chunk", "content": "..."}
      complete -> {"type": "complete", "block": {...AnswerBlock...}, "session_id": "..."}
      error    -> {"type": "error", "content": "..."}
      warning  -> {"type": "warning", "content": "..."}
    """
    await manager.connect(websocket, client_id)

    current_task: Optional[asyncio.Task] = None

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)

            msg_type: str = message.get("type", "chat")
            token: str = message.get("token", "")
            course_id: Optional[str] = message.get("course_id")

            # --- 公共认证 ---
            if not token or not course_id:
                await manager.send_message(client_id, {"type": "error", "content": "缺少 token 或 course_id"})
                continue

            try:
                auth_payload = auth_service.decode_access_token(token)
                user_id = int(auth_payload["sub"])
            except Exception as e:
                await manager.send_message(client_id, {"type": "error", "content": f"认证失败: {e}"})
                continue

            course = course_service.get_course_by_code(course_id)
            if not course:
                await manager.send_message(client_id, {"type": "error", "content": f"课程 {course_id} 不存在"})
                continue

            session_code: Optional[str] = message.get("session_id")
            if not session_code:
                default_session = session_service.ensure_default_session(course_id=course["id"], user_id=user_id)
                session_code = default_session["session_code"]

            session = session_service.get_session_by_code(session_code=session_code, user_id=user_id)
            if not session or int(session["course_id"]) != int(course["id"]):
                await manager.send_message(client_id, {"type": "error", "content": "session 不存在或不属于当前课程"})
                continue

            agent_manager = websocket.app.state.agent_manager
            agent = await agent_manager.get_agent(course_id)
            if not agent:
                await manager.send_message(client_id, {"type": "error", "content": f"未找到课程 {course_id} 的 Agent"})
                continue

            # 若上一个流式任务仍在运行，先取消
            if current_task and not current_task.done():
                current_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await current_task

            _session_id: int = session["id"]
            _session_code: str = session_code

            # ── 消息类型分发 ──────────────────────────────────────────────

            if msg_type in ("quiz_submit", "quiz_abandon"):
                quiz_block_id: Optional[str] = message.get("quiz_block_id")
                answers: List[Dict[str, Any]] = message.get("answers") or []
                status_str = "submitted" if msg_type == "quiz_submit" else "abandoned"

                if not quiz_block_id:
                    await manager.send_message(client_id, {"type": "error", "content": "缺少 quiz_block_id"})
                    continue

                current_task = asyncio.create_task(
                    _run_quiz_submit(
                        client_id=client_id,
                        agent=agent,
                        agent_manager=agent_manager,
                        course_id=course_id,
                        session_id=_session_id,
                        session_code=_session_code,
                        quiz_block_id=quiz_block_id,
                        answers=answers,
                        status=status_str,
                    )
                )
            else:
                # 普通聊天（兼容 type=chat 与无 type 字段的旧格式）
                question: Optional[str] = message.get("question")

                if not question or not question.strip():
                    await manager.send_message(client_id, {"type": "error", "content": "问题不能为空"})
                    continue
                if len(question.strip()) > settings.max_question_length:
                    await manager.send_message(client_id, {
                        "type": "error",
                        "content": f"问题过长，最多 {settings.max_question_length} 字符",
                    })
                    continue

                current_task = asyncio.create_task(
                    _run_chat_stream(
                        client_id=client_id,
                        agent=agent,
                        session_id=_session_id,
                        session_code=_session_code,
                        question=question.strip(),
                    )
                )

            try:
                await current_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                await manager.send_message(client_id, {"type": "error", "content": f"处理请求时发生错误: {e}"})

    except WebSocketDisconnect:
        if current_task and not current_task.done():
            current_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await current_task
        manager.disconnect(client_id)
    except Exception as e:
        if current_task and not current_task.done():
            current_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await current_task
        manager.disconnect(client_id)
        print(f"WebSocket error: {e}")


# ---------------------------------------------------------------------------
# 普通聊天流式任务
# ---------------------------------------------------------------------------

async def _run_chat_stream(
    client_id: str,
    agent,
    session_id: int,
    session_code: str,
    question: str,
) -> None:
    """普通聊天流式生成并推送 chunk，完成后发 complete。"""
    mgr = agent.context_manager
    mgr.load(session_id)
    deser_warnings = mgr.flush_warnings(session_id)
    for w in deser_warnings:
        await manager.send_message(client_id, {"type": "warning", "content": w})

    try:
        async for chunk in agent.ask_stream(session_id, question, react=True):
            await manager.send_message(client_id, {"type": "chunk", "content": chunk})
    except ContextSerializationError as exc:
        await manager.send_message(client_id, {"type": "error", "content": f"上下文序列化失败: {exc}"})
        return

    answer_block = agent.last_stream_answer_block
    if answer_block is None:
        await manager.send_message(client_id, {"type": "error", "content": "流式生成完成但未找到 AnswerBlock"})
        return

    await manager.send_message(client_id, {
        "type": "complete",
        "block": answer_block.to_dict(),
        "session_id": session_code,
    })


# ---------------------------------------------------------------------------
# 出题提交 / 放弃流式任务
# ---------------------------------------------------------------------------

async def _run_quiz_submit(
    client_id: str,
    agent,
    agent_manager,
    course_id: str,
    session_id: int,
    session_code: str,
    quiz_block_id: str,
    answers: List[Dict[str, Any]],
    status: str,  # "submitted" | "abandoned"
) -> None:
    """
    处理用户作答提交 / 放弃：
      1. 校验 quiz block 存在且未被已作答 ReturnBlock 引用
      2. 从题库重查完整题目（含标答）
      3. 构建作答 ReturnBlock（visible_to_llm=True，content 为批改 prompt）
      4. 触发续轮流式批改（不追加 QuestionBlock）
    """
    mgr = agent.context_manager
    mgr.load(session_id)

    ctx = mgr.get_context(session_id)

    # 校验 quiz block
    quiz_block = ctx.get_by_id(quiz_block_id)
    if quiz_block is None:
        await manager.send_message(client_id, {"type": "error", "content": f"quiz_block_id {quiz_block_id} 不存在"})
        return
    if not (isinstance(quiz_block, FunctionBlock) and quiz_block.function_name == settings.quiz_set_function_name):
        await manager.send_message(client_id, {"type": "error", "content": "指定的 block 不是合法的题单 block"})
        return

    # 校验未重复提交
    for block in ctx:
        if (
            block.block_type == BlockType.RETURN
            and hasattr(block, "call_block_id")
            and block.call_block_id == quiz_block_id
        ):
            await manager.send_message(client_id, {"type": "error", "content": "该题单已有作答记录，不可重复提交"})
            return

    # 从 FunctionBlock.arguments 取题目 id 列表
    quiz_questions: List[Dict[str, Any]] = list(quiz_block.arguments.get("questions", []))
    question_ids: List[str] = [str(q.get("id", "")) for q in quiz_questions if q.get("id")]

    # 构建 stems_preview
    preview_len: int = settings.quiz_return_stem_preview_length
    stems_preview: List[str] = [
        str(q.get("stem", ""))[:preview_len]
        for q in quiz_questions
    ]

    # 从题库重查含标答的完整题目（放弃时不拼批改 prompt，但仍拉题以备后续 AI 主动讲解）
    vector_store = agent_manager.vector_store
    full_questions: List[Dict[str, Any]] = []
    if question_ids:
        try:
            full_questions = await question_bank_service.get_questions_by_ids(
                vector_store=vector_store,
                course_code=course_id,
                question_ids=question_ids,
            )
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("_run_quiz_submit: 拉取完整题目失败: %s", exc)

    # 构建 ReturnBlock
    if status == "submitted" and full_questions:
        llm_content = build_quiz_llm_prompt(
            quiz_block_id=quiz_block_id,
            full_questions=full_questions,
            answers=answers,
        )
        visible_to_llm = True
    else:
        llm_content = f"[针对题单 quiz_{quiz_block_id}] 用户选择放弃作答。"
        visible_to_llm = True

    return_value = {
        "status": status,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "quiz_block_id": quiz_block_id,
        "answers": answers,
        "stems_preview": stems_preview,
    }

    return_block = ReturnBlock(
        role=BlockRole.USER,
        content=llm_content,
        block_index=0,
        call_block_id=quiz_block_id,
        return_value=return_value,
        visible_to_llm=visible_to_llm,
        color=settings.quiz_function_block_color,
    )
    mgr.append_block(session_id, return_block)

    # 续轮流式批改（不写新 QuestionBlock；以 llm_content 的前100字作为 RAG 查询串）
    rag_query = llm_content[:100]

    try:
        async for chunk in agent.ask_stream(
            session_id=session_id,
            question=rag_query,
            react=True,
            append_user_question_block=False,
        ):
            await manager.send_message(client_id, {"type": "chunk", "content": chunk})
    except ContextSerializationError as exc:
        await manager.send_message(client_id, {"type": "error", "content": f"上下文序列化失败: {exc}"})
        return

    answer_block = agent.last_stream_answer_block
    if answer_block is None:
        await manager.send_message(client_id, {"type": "error", "content": "流式生成完成但未找到 AnswerBlock"})
        return

    await manager.send_message(client_id, {
        "type": "complete",
        "block": answer_block.to_dict(),
        "session_id": session_code,
    })
