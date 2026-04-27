"""
Celery异步任务定义
用于处理耗时的后台任务
"""

from celery import Celery
from app.config import settings

# 创建Celery应用
celery_app = Celery(
    "edu_agent_tasks",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend
)

# Celery配置
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 任务最长执行时间5分钟
    worker_prefetch_multiplier=1,  # 每次只预取一个任务
)


@celery_app.task(bind=True, name="process_pdf_task")
def process_pdf_task(self, course_id: str, pdf_path: str):
    """
    处理PDF文件的异步任务
    
    Args:
        course_id: 课程ID
        pdf_path: PDF文件路径
    
    Returns:
        处理结果
    """
    import asyncio
    from app.knowledge.material.pdf_processor import PDFProcessor
    from app.knowledge.material.text_splitter import TextSplitter
    from app.knowledge.vector_store import get_vector_store
    from app.knowledge.embeddings import get_embedding_model
    
    async def process():
        # 初始化组件
        processor = PDFProcessor()
        splitter = TextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap
        )
        vector_store = await get_vector_store()
        
        # 更新任务状态
        self.update_state(state="PROCESSING", meta={"step": "extracting_text"})
        
        # 提取文本
        pages = await processor.extract_text(pdf_path)
        
        self.update_state(state="PROCESSING", meta={"step": "splitting_text"})
        
        # 分块
        chunks = splitter.split_text(pages, metadata={"source": pdf_path})
        
        self.update_state(state="PROCESSING", meta={"step": "embedding"})
        
        # 添加到向量存储
        documents = [{"content": c["content"], "metadata": c["metadata"]} for c in chunks]
        count = await vector_store.add_documents(f"course_{course_id}", documents)
        
        return {
            "status": "success",
            "chunks_added": count,
            "pdf_path": pdf_path
        }
    
    # 运行异步任务
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(process())
        return result
    finally:
        loop.close()


@celery_app.task(bind=True, name="answer_question_task")
def answer_question_task(
    self, 
    course_id: str, 
    question: str, 
    history: list = None
):
    """
    回答问题的异步任务（用于处理复杂问题）
    
    Args:
        course_id: 课程ID
        question: 问题
        history: 对话历史
    
    Returns:
        回答结果
    """
    import asyncio
    from app.agents.agent_manager import AgentManager
    
    async def answer():
        manager = AgentManager()
        await manager.initialize()
        
        agent = await manager.get_agent(course_id)
        if not agent:
            return {"error": f"未找到课程 {course_id}"}
        
        # 转换历史格式
        history_tuples = None
        if history:
            history_tuples = [(h["role"], h["content"]) for h in history]
        
        result = await agent.answer(question, history=history_tuples)
        
        await manager.shutdown()
        return result
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(answer())
        return result
    finally:
        loop.close()


@celery_app.task(name="cleanup_old_cache")
def cleanup_old_cache():
    """清理过期的缓存"""
    from datetime import datetime, timedelta
    from app.services.qa_service import qa_service
    
    # 清理超过1小时的缓存
    qa_service.clear_cache()
    return {"status": "cleaned"}

