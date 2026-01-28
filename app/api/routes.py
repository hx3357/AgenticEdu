"""
API 路由定义
"""

from typing import Optional, List
from fastapi import APIRouter, HTTPException, Request, UploadFile, File, BackgroundTasks
from pydantic import BaseModel, Field

router = APIRouter(tags=["问答服务"])


# ============================================
# 请求/响应模型
# ============================================

class Message(BaseModel):
    """对话消息"""
    role: str = Field(..., description="角色: user/assistant")
    content: str = Field(..., description="消息内容")


class AskRequest(BaseModel):
    """问答请求"""
    course_id: str = Field(..., description="课程ID")
    question: str = Field(..., description="用户问题")
    user_id: Optional[str] = Field(None, description="用户ID（可选）")
    history: Optional[List[Message]] = Field(default=[], description="对话历史")


class AskResponse(BaseModel):
    """问答响应"""
    answer: str = Field(..., description="回答内容")
    sources: List[str] = Field(default=[], description="参考来源")
    course_id: str = Field(..., description="课程ID")


class AsyncTaskResponse(BaseModel):
    """异步任务响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")


class CourseInfo(BaseModel):
    """课程信息"""
    course_id: str
    course_name: str
    document_count: int
    status: str


# ============================================
# 问答相关接口
# ============================================

@router.post("/ask", response_model=AskResponse, summary="同步问答")
async def ask_question(request: Request, body: AskRequest):
    """
    同步问答接口
    
    - **course_id**: 课程ID，用于选择对应的Agent
    - **question**: 用户的问题
    - **history**: 可选的对话历史，用于多轮对话
    """
    agent_manager = request.app.state.agent_manager
    
    try:
        # 获取对应课程的Agent
        agent = await agent_manager.get_agent(body.course_id)
        if not agent:
            raise HTTPException(
                status_code=404, 
                detail=f"未找到课程 {body.course_id} 的Agent"
            )
        
        # 转换历史消息格式
        history = [(msg.role, msg.content) for msg in body.history] if body.history else []
        
        # 调用Agent回答问题
        result = await agent.answer(body.question, history=history)
        
        return AskResponse(
            answer=result["answer"],
            sources=result.get("sources", []),
            course_id=body.course_id
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理问题时发生错误: {str(e)}")


@router.post("/ask/async", response_model=AsyncTaskResponse, summary="异步问答")
async def ask_question_async(
    request: Request, 
    body: AskRequest,
    background_tasks: BackgroundTasks
):
    """
    异步问答接口（适合复杂问题）
    
    返回任务ID，通过 /task/{task_id} 查询结果
    """
    import uuid
    
    agent_manager = request.app.state.agent_manager
    
    # 检查Agent是否存在
    agent = await agent_manager.get_agent(body.course_id)
    if not agent:
        raise HTTPException(
            status_code=404, 
            detail=f"未找到课程 {body.course_id} 的Agent"
        )
    
    # 生成任务ID
    task_id = str(uuid.uuid4())
    
    # 添加后台任务
    background_tasks.add_task(
        agent_manager.process_async_task,
        task_id=task_id,
        course_id=body.course_id,
        question=body.question,
        history=body.history
    )
    
    return AsyncTaskResponse(
        task_id=task_id,
        status="processing"
    )


@router.get("/task/{task_id}", summary="查询异步任务结果")
async def get_task_result(request: Request, task_id: str):
    """查询异步问答任务的结果"""
    agent_manager = request.app.state.agent_manager
    result = await agent_manager.get_task_result(task_id)
    
    if result is None:
        return {"task_id": task_id, "status": "processing"}
    
    return {
        "task_id": task_id,
        "status": "completed",
        "result": result
    }


# ============================================
# 课程管理接口
# ============================================

@router.get("/courses", response_model=List[CourseInfo], summary="获取所有课程")
async def list_courses(request: Request):
    """获取所有已注册的课程列表"""
    agent_manager = request.app.state.agent_manager
    courses = await agent_manager.list_courses()
    return courses


@router.post("/courses/{course_id}/upload", summary="上传课程教材")
async def upload_course_material(
    request: Request,
    course_id: str,
    course_name: str,
    files: List[UploadFile] = File(..., description="PDF教材文件")
):
    """
    上传课程教材PDF文件
    
    - 支持批量上传多个PDF
    - 上传后会自动处理并建立知识库
    """
    agent_manager = request.app.state.agent_manager
    
    # 验证文件类型
    for file in files:
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(
                status_code=400, 
                detail=f"文件 {file.filename} 不是PDF格式"
            )
    
    try:
        # 处理上传的文件
        result = await agent_manager.add_course_materials(
            course_id=course_id,
            course_name=course_name,
            files=files
        )
        
        return {
            "message": "教材上传成功",
            "course_id": course_id,
            "processed_files": result["processed_files"],
            "total_chunks": result["total_chunks"]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理教材时发生错误: {str(e)}")


@router.delete("/courses/{course_id}", summary="删除课程")
async def delete_course(request: Request, course_id: str):
    """删除课程及其知识库"""
    agent_manager = request.app.state.agent_manager
    
    success = await agent_manager.remove_course(course_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"课程 {course_id} 不存在")
    
    return {"message": f"课程 {course_id} 已删除"}


# ============================================
# 系统管理接口
# ============================================

@router.get("/system/info", summary="系统信息")
async def system_info(request: Request):
    """获取系统运行信息"""
    agent_manager = request.app.state.agent_manager
    
    return {
        "total_courses": len(await agent_manager.list_courses()),
        "llm_provider": agent_manager.llm_provider,
        "vector_db_type": agent_manager.vector_db_type,
        "status": "running"
    }


if __name__ == "__main__":
    # Test api
    
    pass