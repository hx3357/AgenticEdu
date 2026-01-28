"""
WebSocket 路由 - 支持流式输出
"""

import json
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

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
    请求: {"course_id": "xxx", "question": "xxx", "history": [...]}
    响应: {"type": "chunk/complete/error", "content": "xxx"}
    """
    await manager.connect(websocket, client_id)
    
    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            message = json.loads(data)
            
            course_id = message.get("course_id")
            question = message.get("question")
            history = message.get("history", [])
            
            if not course_id or not question:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": "缺少 course_id 或 question 参数"
                })
                continue
            
            # 获取Agent管理器
            agent_manager = websocket.app.state.agent_manager
            
            try:
                # 获取Agent
                agent = await agent_manager.get_agent(course_id)
                if not agent:
                    await manager.send_message(client_id, {
                        "type": "error",
                        "content": f"未找到课程 {course_id} 的Agent"
                    })
                    continue
                
                # 流式回答
                async for chunk in agent.answer_stream(question, history=history):
                    await manager.send_message(client_id, {
                        "type": "chunk",
                        "content": chunk
                    })
                
                # 发送完成消息
                await manager.send_message(client_id, {
                    "type": "complete",
                    "content": ""
                })
                
            except Exception as e:
                await manager.send_message(client_id, {
                    "type": "error",
                    "content": f"处理问题时发生错误: {str(e)}"
                })
    
    except WebSocketDisconnect:
        manager.disconnect(client_id)
    except Exception as e:
        manager.disconnect(client_id)
        print(f"WebSocket error: {e}")

