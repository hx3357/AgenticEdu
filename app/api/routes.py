"""
API 路由定义
"""

import os
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Request, UploadFile, File, BackgroundTasks, Depends, Form
from pydantic import BaseModel, Field

from app.api.dependencies import get_current_user, require_roles
from app.config import settings
from app.services.auth_service import auth_service
from app.services.course_service import course_service
from app.knowledge.questionbank.question_bank_service import question_bank_service
from app.services.session_service import session_service
from app.agents.context.errors import ContextSerializationError
from app.knowledge.material.file_processors import UnsupportedFileTypeError
from app.utils.id_generator import generate_course_code

router = APIRouter(tags=["问答服务"])


# ============================================
# 请求/响应模型
# ============================================


class AskRequest(BaseModel):
    """问答请求"""
    course_id: str = Field(..., description="课程ID")
    question: str = Field(..., description="用户问题")
    session_id: Optional[str] = Field(None, description="会话ID（可选，不传则使用默认会话）")


class ReferenceChunkResponse(BaseModel):
    id: int
    content: str
    source: str
    page: str
    score: float


class AskResponse(BaseModel):
    """问答响应（AnswerBlock 的 API 表示）"""
    block_id: str
    block_index: int
    block_type: str
    role: str
    content: str
    reference: List[ReferenceChunkResponse] = []
    course_id: str
    session_id: str
    warnings: List[str] = []


class AsyncTaskResponse(BaseModel):
    """异步任务响应"""
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")


class CourseInfo(BaseModel):
    """课程信息"""
    course_id: str
    course_name: str
    description: str = ""
    thumbnail_path: str = ""
    class_time: str = ""
    semester: str = ""
    department: str = ""
    document_count: int
    status: str
    status_flags: List[str] = []
    teacher_id: Optional[int] = None


class CourseCreateRequest(BaseModel):
    course_name: str = Field(..., description="课程名称")
    description: str = Field(default="", description="课程描述（system prompt来源）")
    class_time: str = Field(default="", description="上课时间")
    semester: str = Field(default="", description="学期")
    department: str = Field(default="", description="科系")


class CourseUpdateRequest(BaseModel):
    course_name: Optional[str] = None
    description: Optional[str] = None
    class_time: Optional[str] = None
    semester: Optional[str] = None
    department: Optional[str] = None


class SessionCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, description="会话名称")


def _ensure_can_modify_course(course: dict, user: dict) -> None:
    """校验当前用户是否有权修改指定课程（管理员不受限，教师只能操作自己的课程）"""
    if user["role"] == "admin":
        return
    if user["role"] == "teacher" and course.get("teacher_id") == user["id"]:
        return
    raise HTTPException(status_code=403, detail="无权操作该课程")


def _resolve_or_create_session(course_code: str, user_id: int, session_code: Optional[str]) -> dict:
    course = course_service.get_course_by_code(course_code)
    if not course:
        raise HTTPException(status_code=404, detail=f"课程 {course_code} 不存在")

    if session_code:
        sess = session_service.get_session_by_code(session_code, user_id=user_id)
        if not sess:
            raise HTTPException(status_code=404, detail=f"会话 {session_code} 不存在")
        if int(sess["course_id"]) != int(course["id"]):
            raise HTTPException(status_code=400, detail="会话不属于当前课程")
        return sess

    return session_service.ensure_default_session(course_id=course["id"], user_id=user_id)


# ============================================
# 问答相关接口
# ============================================

@router.post("/ask", response_model=AskResponse, summary="同步问答")
async def ask_question(request: Request, body: AskRequest):
    """
    同步问答接口

    - **course_id**: 课程ID
    - **question**: 用户的问题
    - **session_id**: 可选，不传则使用默认会话
    """
    agent_manager = request.app.state.agent_manager

    try:
        # 解析用户身份
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "", 1)
            payload = auth_service.decode_access_token(token)
            user_id = int(payload["sub"])
        else:
            raise HTTPException(status_code=401, detail="缺少认证信息")

        session = _resolve_or_create_session(
            course_code=body.course_id,
            user_id=user_id,
            session_code=body.session_id,
        )

        agent = await agent_manager.get_agent(body.course_id)
        if not agent:
            raise HTTPException(status_code=404, detail=f"未找到课程 {body.course_id} 的Agent")

        try:
            answer_block = await agent.ask(session_id=session["id"], question=body.question)
        except ContextSerializationError as exc:
            raise HTTPException(status_code=500, detail=f"上下文序列化失败: {exc}")

        # 取出并清空反序列化警告（加载 context 时可能产生）
        deser_warnings = agent.context_manager.flush_warnings(session["id"])

        return AskResponse(
            block_id=answer_block.block_id,
            block_index=answer_block.block_index,
            block_type=answer_block.block_type.value,
            role=answer_block.role.value,
            content=answer_block.content,
            reference=[r.__dict__ for r in answer_block.reference],
            course_id=body.course_id,
            session_id=session["session_code"],
            warnings=deser_warnings,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理问题时发生错误: {str(e)}")


@router.post("/ask/async", response_model=AsyncTaskResponse, summary="异步问答")
async def ask_question_async(
    request: Request,
    body: AskRequest,
    background_tasks: BackgroundTasks,
):
    """
    异步问答接口（适合复杂问题）

    返回任务ID，通过 /task/{task_id} 查询结果
    """
    import uuid

    agent_manager = request.app.state.agent_manager

    agent = await agent_manager.get_agent(body.course_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"未找到课程 {body.course_id} 的Agent")

    # 解析用户身份
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.replace("Bearer ", "", 1)
        payload = auth_service.decode_access_token(token)
        user_id = int(payload["sub"])
    else:
        raise HTTPException(status_code=401, detail="缺少认证信息")

    session = _resolve_or_create_session(
        course_code=body.course_id,
        user_id=user_id,
        session_code=body.session_id,
    )

    task_id = str(uuid.uuid4())
    background_tasks.add_task(
        agent_manager.process_async_task,
        task_id=task_id,
        course_id=body.course_id,
        session_id=session["id"],
        question=body.question,
    )

    return AsyncTaskResponse(task_id=task_id, status="processing")


@router.get("/task/{task_id}", summary="查询异步任务结果")
async def get_task_result(request: Request, task_id: str):
    """查询异步问答任务的结果"""
    agent_manager = request.app.state.agent_manager
    result = await agent_manager.get_task_result(task_id)

    if result is None:
        return {"task_id": task_id, "status": "processing"}

    return {"task_id": task_id, "status": "completed", "result": result}


# ============================================
# 课程管理接口
# ============================================

@router.get("/courses", response_model=List[CourseInfo], summary="获取所有课程")
async def list_courses(
    request: Request,
    _: dict = Depends(get_current_user),
):
    """获取所有已注册的课程列表"""
    agent_manager = request.app.state.agent_manager
    courses = await agent_manager.list_courses()
    return courses


@router.post("/courses", summary="创建课程")
async def create_course(
    request: Request,
    body: CourseCreateRequest,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    agent_manager = request.app.state.agent_manager
    # 自动生成唯一 course_code，冲突时重试
    code = None
    for _ in range(settings.course_code_max_retries):
        candidate = generate_course_code()
        if not course_service.get_course_by_code(candidate):
            code = candidate
            break
    if code is None:
        raise HTTPException(status_code=500, detail="生成课程ID失败，请重试")

    course = await agent_manager.create_or_update_course(
        course_id=code,
        course_name=body.course_name,
        description=body.description,
        class_time=body.class_time,
        semester=body.semester,
        department=body.department,
        teacher_id=current_user["id"],
    )
    return {"message": "课程创建成功", "course": course}


@router.get("/courses/{course_id}", summary="获取课程详情")
async def get_course_detail(
    course_id: str,
    _: dict = Depends(get_current_user),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    materials = course_service.list_course_materials(course["id"])
    has_question_bank = question_bank_service.has_bank(course["id"])
    return {"course": {**dict(course), "has_question_bank": has_question_bank}, "materials": materials}


@router.put("/courses/{course_id}", summary="更新课程信息")
async def update_course(
    request: Request,
    course_id: str,
    body: CourseUpdateRequest,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    agent_manager = request.app.state.agent_manager
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")

    _ensure_can_modify_course(course, current_user)

    payload = body.model_dump(exclude_none=True)
    updated = course_service.update_course(course["id"], payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="课程不存在")

    await agent_manager.create_or_update_course(
        course_id=course_id,
        course_name=updated["course_name"],
        description=updated["description"],
        class_time=updated["class_time"],
        semester=updated["semester"],
        department=updated["department"],
        teacher_id=updated.get("teacher_id"),
        thumbnail_path=updated["thumbnail_path"],
    )
    return {"message": "课程更新成功", "course": updated}


@router.post("/courses/{course_id}/thumbnail", summary="上传课程缩略图")
async def upload_course_thumbnail(
    course_id: str,
    file: UploadFile = File(..., description="课程缩略图"),
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")

    _ensure_can_modify_course(course, current_user)

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="仅支持 png/jpg/jpeg/webp")

    os.makedirs(settings.course_thumbnail_dir, exist_ok=True)
    filename = f"{course_id}{ext}"
    save_path = os.path.join(settings.course_thumbnail_dir, filename)
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    thumbnail_path = os.path.relpath(save_path, start=".").replace("\\", "/")
    updated = course_service.update_course(course["id"], {"thumbnail_path": thumbnail_path})
    return {"message": "缩略图上传成功", "thumbnail_path": updated["thumbnail_path"]}


@router.post("/courses/{course_id}/upload", summary="上传课程教材")
async def upload_course_material(
    request: Request,
    course_id: str,
    course_name: str = Form(...),
    files: List[UploadFile] = File(..., description="教材文件（支持 PDF / TXT / MD）"),
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    """
    上传课程教材文件

    - 支持批量上传多个文件（PDF / TXT / MD）
    - 上传后会自动处理并建立知识库
    """
    agent_manager = request.app.state.agent_manager

    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    _ensure_can_modify_course(course, current_user)

    # 验证文件类型（数据驱动，从配置读取允许的扩展名）
    allowed = {e.lower() for e in settings.supported_material_extensions}
    for file in files:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"文件 {file.filename} 格式不受支持（允许：{sorted(allowed)}）",
            )

    try:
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

    except UnsupportedFileTypeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理教材时发生错误: {str(e)}")


@router.get("/courses/{course_id}/materials", summary="查看课程教材")
async def list_course_materials(
    course_id: str,
    _: dict = Depends(get_current_user),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    materials = course_service.list_course_materials(course["id"])
    return {"materials": materials}


@router.delete("/courses/{course_id}/materials/{material_id}", summary="删除课程教材记录")
async def delete_course_material(
    request: Request,
    course_id: str,
    material_id: int,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")

    _ensure_can_modify_course(course, current_user)
    material = course_service.delete_course_material(material_id=material_id, course_id=course["id"])
    if not material:
        raise HTTPException(status_code=404, detail="教材记录不存在")
    if os.path.exists(material["file_path"]):
        os.remove(material["file_path"])

    # 同步清除向量数据库中该教材的分块
    agent_manager = request.app.state.agent_manager
    agent = agent_manager.agents.get(course_id)
    if agent:
        await agent.delete_material_from_knowledge_base(material["file_name"])

    return {"message": "教材记录已删除"}


@router.delete("/courses/{course_id}", summary="删除课程")
async def delete_course(
    request: Request,
    course_id: str,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    """删除课程及其知识库"""
    agent_manager = request.app.state.agent_manager

    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail=f"课程 {course_id} 不存在")
    _ensure_can_modify_course(course, current_user)

    success = await agent_manager.remove_course(course_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"课程 {course_id} 不存在")

    return {"message": f"课程 {course_id} 已删除"}


# ============================================
# 系统管理接口
# ============================================

@router.get("/system/info", summary="系统信息")
async def system_info(
    request: Request,
    _: dict = Depends(require_roles(["admin"])),
):
    """获取系统运行信息"""
    agent_manager = request.app.state.agent_manager

    db = course_service.db.conn
    user_count = db.execute("SELECT COUNT(1) AS cnt FROM users").fetchone()["cnt"]
    session_count = db.execute("SELECT COUNT(1) AS cnt FROM chat_sessions").fetchone()["cnt"]
    block_count = db.execute("SELECT COUNT(1) AS cnt FROM context_blocks").fetchone()["cnt"]

    return {
        "total_courses": len(await agent_manager.list_courses()),
        "total_users": user_count,
        "total_sessions": session_count,
        "total_blocks": block_count,
        "llm_provider": agent_manager.llm_provider,
        "vector_db_type": agent_manager.vector_db_type,
        "status": "running"
    }


@router.post("/courses/{course_id}/sessions", summary="创建会话")
async def create_session(
    course_id: str,
    body: SessionCreateRequest,
    current_user: dict = Depends(require_roles(["student", "teacher", "admin"])),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")

    base_title = body.title or settings.new_session_title_prefix
    sess = session_service.create_session(
        course_id=course["id"],
        user_id=current_user["id"],
        title=base_title,
        is_default=False,
    )
    return {"session": sess}


@router.get("/courses/{course_id}/sessions", summary="获取课程会话列表")
async def list_course_sessions(
    course_id: str,
    current_user: dict = Depends(require_roles(["student", "teacher", "admin"])),
):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    default_session = session_service.ensure_default_session(course_id=course["id"], user_id=current_user["id"])
    sessions = session_service.list_sessions(course_id=course["id"], user_id=current_user["id"])
    return {"default_session_id": default_session["session_code"], "sessions": sessions}


@router.get("/sessions/{session_id}", summary="获取会话详情与 context blocks")
async def get_session_detail(
    request: Request,
    session_id: str,
    current_user: dict = Depends(require_roles(["student", "teacher", "admin"])),
):
    """
    获取会话详情及全部 context blocks。
    blocks 已反序列化为完整 dict（含 payload 展开），若反序列化有警告则附在 warnings 字段。
    """
    agent_manager = request.app.state.agent_manager

    sess = session_service.get_session_by_code(session_id, user_id=current_user["id"])
    if not sess:
        raise HTTPException(status_code=404, detail="会话不存在")

    # 通过对应课程的 agent 拿到 ContextManager（确保已初始化），否则直接从 DB 加载
    course_code = None
    course_row = course_service.get_course_by_id(sess["course_id"])
    if course_row:
        course_code = course_row.get("course_code")

    deser_warnings: list = []
    blocks_data: list = []

    if course_code:
        agent = await agent_manager.get_agent(course_code)
        if agent:
            mgr = agent.context_manager
            mgr.reload(sess["id"])
            blocks_data = mgr.to_response_blocks(sess["id"])
            deser_warnings = mgr.flush_warnings(sess["id"])

    if not blocks_data:
        # fallback：直接从 DB 读原始 row 并反序列化
        from app.agents.context.blocks import ContextBlock
        import warnings
        from app.agents.context.errors import BlockDeserializationWarning

        rows = session_service.list_blocks(sess["id"])
        for row in rows:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", BlockDeserializationWarning)
                block = ContextBlock.from_row(row)
            for w in caught:
                deser_warnings.append(str(w.message))
            blocks_data.append(block.to_dict())

    return {"session": sess, "blocks": blocks_data, "warnings": deser_warnings}


@router.post("/sessions/{session_id}/reset", summary="重置会话上下文")
async def reset_session(
    request: Request,
    session_id: str,
    current_user: dict = Depends(require_roles(["student", "teacher", "admin"])),
):
    agent_manager = request.app.state.agent_manager
    sess = session_service.get_session_by_code(session_id, user_id=current_user["id"])
    if not sess:
        raise HTTPException(status_code=404, detail="会话不存在")

    # 同步清空内存中的 ContextManager（如存在）
    course_row = course_service.get_course_by_id(sess["course_id"])
    if course_row:
        agent = await agent_manager.get_agent(course_row.get("course_code", ""))
        if agent:
            # ContextManager.clear 会同时清理内存 Context + 调用持久层 clear
            agent.context_manager.clear(sess["id"])
            return {"message": "会话上下文已重置", "session_id": session_id}

    # fallback：直接操作 DB（对应 agent 未加载的情况）
    session_service.clear_blocks(sess["id"])
    return {"message": "会话上下文已重置", "session_id": session_id}


@router.delete("/sessions/{session_id}", summary="删除会话")
async def delete_session(
    session_id: str,
    current_user: dict = Depends(require_roles(["student", "teacher", "admin"])),
):
    sess = session_service.get_session_by_code(session_id, user_id=current_user["id"])
    if not sess:
        raise HTTPException(status_code=404, detail="会话不存在")
    success = session_service.delete_session(sess["id"], user_id=current_user["id"])
    if not success:
        raise HTTPException(status_code=400, detail="删除会话失败")
    return {"message": "会话已删除"}


# ============================================
# Debug 接口（仅 admin 可用）
# ============================================

class VectorCollectionInfo(BaseModel):
    """向量 collection 信息"""
    name: str
    document_count: int
    course_id: Optional[str] = None
    course_name: Optional[str] = None


class VectorCollectionsResponse(BaseModel):
    """向量 collection 列表响应"""
    collections: List[VectorCollectionInfo]
    default_top_k: int
    max_top_k: int


class VectorQueryRequest(BaseModel):
    """向量检索请求"""
    collection_name: str = Field(..., description="Collection 名称")
    query: str = Field(..., description="查询文本")
    top_k: Optional[int] = Field(None, description="返回结果数量（不传则使用默认值）")


class VectorChunk(BaseModel):
    """向量检索结果 chunk"""
    content: str
    metadata: dict
    score: float


class VectorQueryResponse(BaseModel):
    """向量检索响应"""
    documents: List[VectorChunk]


@router.get(
    "/debug/vector/collections",
    response_model=VectorCollectionsResponse,
    summary="[Debug] 列出所有向量 collection",
)
async def debug_list_vector_collections(
    request: Request,
    _: dict = Depends(require_roles(["admin"])),
):
    """列出向量数据库中所有 collection 及其文档数量，供 admin 调试 RAG 效果使用。"""
    agent_manager = request.app.state.agent_manager
    vector_store = agent_manager.vector_store

    collection_names = await vector_store.list_collections()

    course_prefix = settings.vector_collection_course_prefix
    result: List[VectorCollectionInfo] = []
    for name in collection_names:
        doc_count = await vector_store.get_document_count(name)
        course_id: Optional[str] = None
        course_name: Optional[str] = None
        if name.startswith(course_prefix):
            course_id = name[len(course_prefix):]
            record = course_service.get_course_by_code(course_id)
            if record:
                course_name = record.get("course_name")
        result.append(
            VectorCollectionInfo(
                name=name,
                document_count=doc_count,
                course_id=course_id,
                course_name=course_name,
            )
        )

    return VectorCollectionsResponse(
        collections=result,
        default_top_k=settings.rag_test_default_top_k,
        max_top_k=settings.rag_test_max_top_k,
    )


@router.post(
    "/debug/vector/query",
    response_model=VectorQueryResponse,
    summary="[Debug] 向量检索测试",
)
async def debug_query_vector(
    request: Request,
    body: VectorQueryRequest,
    _: dict = Depends(require_roles(["admin"])),
):
    """对指定 collection 执行向量相似度检索，返回 top_k 个 chunk，供 admin 验证 RAG 效果。"""
    agent_manager = request.app.state.agent_manager
    vector_store = agent_manager.vector_store

    effective_top_k = body.top_k if body.top_k is not None else settings.rag_test_default_top_k
    effective_top_k = max(1, min(effective_top_k, settings.rag_test_max_top_k))

    try:
        raw_docs = await vector_store.search(
            collection_name=body.collection_name,
            query=body.query,
            top_k=effective_top_k,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"向量检索失败: {str(e)}")

    documents = [
        VectorChunk(
            content=doc.get("content", ""),
            metadata=doc.get("metadata", {}),
            score=float(doc.get("score", 0.0)),
        )
        for doc in raw_docs
    ]
    return VectorQueryResponse(documents=documents)


if __name__ == "__main__":
    # Test api
    pass
