"""
WebSocket 路由 - 支持流式输出
"""

import asyncio
import contextlib
import json
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.services.auth_service import auth_service
from app.services.course_service import course_service
from app.services.session_service import session_service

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
    WebSocket 聊天接口 - 支持流式输出
    
    消息格式:
    请求: {"token":"xxx", "course_id": "xxx", "session_id":"xxx", "question": "xxx"}
    响应: {"type": "chunk/complete/error", "content": "xxx"}
    complete 消息的 content 字段为完整回答，前端应以此为准。
    """
    await manager.connect(websocket, client_id)

    # 当前正在执行的流式任务，用于在断开时取消
    current_task: Optional[asyncio.Task] = None

    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            message = json.loads(data)

            token = message.get("token", "")
            course_id = message.get("course_id")
            session_code = message.get("session_id")
            question = message.get("question")

            # --- 输入校验 ---
            if not token or not course_id or not question or not question.strip():
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": "缺少 token/course_id 参数，或问题不能为空"
                })
                continue

            if len(question.strip()) > settings.max_question_length:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"问题过长，最多 {settings.max_question_length} 字符"
                })
                continue

            # --- 认证 ---
            try:
                payload = auth_service.decode_access_token(token)
                user_id = int(payload["sub"])
            except Exception as e:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"认证失败: {str(e)}"
                })
                continue

            # --- 课程与会话校验 ---
            course = course_service.get_course_by_code(course_id)
            if not course:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"课程 {course_id} 不存在"
                })
                continue

            if not session_code:
                default_session = session_service.ensure_default_session(course_id=course["id"], user_id=user_id)
                session_code = default_session["session_code"]

            session = session_service.get_session_by_code(session_code=session_code, user_id=user_id)
            if not session or int(session["course_id"]) != int(course["id"]):
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": "session 不存在或不属于当前课程"
                })
                continue

            history_messages = session_service.get_message_history_for_llm(
                session_id=session["id"],
                limit=settings.session_history_limit,
            )

            # 获取Agent
            agent_manager = websocket.app.state.agent_manager
            agent = await agent_manager.get_agent(course_id)
            if not agent:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"未找到课程 {course_id} 的Agent"
                })
                continue

            # 若上一个流式任务仍在运行（用户连续发送），先取消
            if current_task and not current_task.done():
                current_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await current_task

            # 捕获局部变量供闭包使用
            _session_id = session["id"]
            _session_code = session_code
            _question = question.strip()
            _history = history_messages

            async def _run_stream(sess_id: int, sess_code: str, q: str, hist: list) -> None:
                """流式生成并推送 chunk，完成后持久化消息。可被外部 cancel。"""
                answer_buffer = []
                async for chunk in agent.answer_stream(q, history_messages=hist):
                    answer_buffer.append(chunk)
                    await manager.send_message(client_id, {
                        "type": "chunk",
                        "content": chunk
                    })

                full_answer = "".join(answer_buffer).strip()
                session_service.append_message(sess_id, "user", q)
                session_service.append_message(sess_id, "assistant", full_answer)

                # complete 消息携带完整回答，前端以 content 为权威值
                await manager.send_message(client_id, {
                    "type": "complete",
                    "content": full_answer,
                    "session_id": sess_code
                })

            current_task = asyncio.create_task(
                _run_stream(_session_id, _session_code, _question, _history)
            )

            try:
                await current_task
            except asyncio.CancelledError:
                # 任务被取消（如用户断开后重新发问），静默处理
                pass
            except Exception as e:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"处理问题时发生错误: {str(e)}"
                })

    except WebSocketDisconnect:
        # 客户端断开：取消正在进行的流式任务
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
