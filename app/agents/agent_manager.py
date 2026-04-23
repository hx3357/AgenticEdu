"""
Agent管理器
负责创建、管理和调度所有课程Agent
"""

import os
import asyncio
from typing import Optional, List, Dict, Any
from fastapi import UploadFile

from app.config import settings
from app.agents.course_agent import CourseAgent
from app.llm import get_llm_adapter
from app.knowledge.vector_store import get_vector_store
from app.knowledge.pdf_processor import PDFProcessor
from app.knowledge.text_splitter import TextSplitter
from app.services.course_service import course_service


class AgentManager:
    """
    Agent Manager Class
    Manage all agents and their interactions
    Agent data is stored in the vector database
    """
    
    def __init__(self):
        self.agents: Dict[str, CourseAgent] = {}
        self.llm_adapter = None
        self.vector_store = None
        self.pdf_processor = PDFProcessor()
        self.text_splitter = TextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap
        )
        
        # 异步任务结果缓存（生产环境应使用Redis）
        self._task_results: Dict[str, Any] = {}
        
        self.llm_provider = settings.default_llm_provider
        self.vector_db_type = settings.vector_db_type
    
    async def initialize(self) -> None:
        """初始化管理器"""
        # 初始化LLM适配器
        self.llm_adapter = get_llm_adapter(settings.default_llm_provider)
        
        # 初始化向量存储
        self.vector_store = await get_vector_store()
        
        # 确保存储目录存在
        os.makedirs(settings.pdf_storage_dir, exist_ok=True)
        os.makedirs(settings.chroma_persist_dir, exist_ok=True)
        
        # 加载已存在的课程
        await self._load_existing_courses()
    
    async def _load_existing_courses(self) -> None:
        """加载已存在的课程（优先从数据库恢复）"""
        courses = course_service.list_courses()
        for course in courses:
            await self._create_agent(
                course_id=course["course_code"],
                course_name=course["course_name"],
                course_description=course.get("description", ""),
            )

    async def _create_agent(
        self,
        course_id: str,
        course_name: str,
        course_description: str = "",
    ) -> CourseAgent:
        """创建新的课程Agent"""
        agent = CourseAgent(
            course_id=course_id,
            course_name=course_name,
            course_description=course_description,
            llm_adapter=self.llm_adapter,
            vector_store=self.vector_store,
            retrieval_top_k=settings.retrieval_top_k
        )
        await agent.initialize()
        self.agents[course_id] = agent
        return agent
    
    async def get_agent(self, course_id: str) -> Optional[CourseAgent]:
        """获取指定课程的Agent"""
        return self.agents.get(course_id)
    
    async def list_courses(self) -> List[Dict[str, Any]]:
        """列出所有课程"""
        courses = []
        for course_id, agent in self.agents.items():
            doc_count = await agent.get_document_count()
            course_record = course_service.get_course_by_code(course_id) or {}

            # 根据课程元信息推导状态标志
            flags: List[str] = []
            if not (course_record.get("description") or "").strip():
                flags.append(settings.course_status_missing_description)
            if doc_count == 0:
                flags.append(settings.course_status_no_materials)

            courses.append({
                "course_id": course_id,
                "course_name": agent.course_name,
                "description": course_record.get("description", ""),
                "thumbnail_path": course_record.get("thumbnail_path", ""),
                "class_time": course_record.get("class_time", ""),
                "semester": course_record.get("semester", ""),
                "department": course_record.get("department", ""),
                "document_count": doc_count,
                "status": "active" if agent.is_initialized else "inactive",
                "status_flags": flags,
                "teacher_id": course_record.get("teacher_id"),
            })
        return courses

    async def create_or_update_course(
        self,
        course_id: str,
        course_name: str,
        description: str = "",
        class_time: str = "",
        semester: str = "",
        department: str = "",
        teacher_id: Optional[int] = None,
        thumbnail_path: str = "",
    ) -> Dict[str, Any]:
        course = course_service.get_course_by_code(course_id)
        if course:
            payload = {
                "course_name": course_name,
                "description": description,
                "class_time": class_time,
                "semester": semester,
                "department": department,
                "teacher_id": teacher_id,
            }
            if thumbnail_path:
                payload["thumbnail_path"] = thumbnail_path
            course = course_service.update_course(course["id"], payload)
        else:
            course = course_service.create_course(
                course_code=course_id,
                course_name=course_name,
                description=description,
                class_time=class_time,
                semester=semester,
                department=department,
                teacher_id=teacher_id,
                thumbnail_path=thumbnail_path,
            )

        agent = self.agents.get(course_id)
        if not agent:
            await self._create_agent(
                course_id=course_id,
                course_name=course_name,
                course_description=description,
            )
        else:
            agent.course_name = course_name
            agent.course_description = description
        return course
    
    async def add_course_materials(
        self, 
        course_id: str, 
        course_name: str,
        files: List[UploadFile]
    ) -> Dict[str, Any]:
        """
        添加课程教材
        
        Args:
            course_id: 课程ID
            course_name: 课程名称
            files: 上传的PDF文件列表
        
        Returns:
            处理结果信息
        """
        course = course_service.get_course_by_code(course_id)
        if not course:
            raise ValueError(f"课程 {course_id} 不存在，请先创建课程")

        # 确保Agent存在
        agent = self.agents.get(course_id)
        if not agent:
            agent = await self._create_agent(
                course_id=course_id,
                course_name=course_name,
                course_description=course.get("description", ""),
            )
        
        processed_files = []
        total_chunks = 0
        
        for file in files:
            # 保存文件
            file_path = os.path.join(
                settings.pdf_storage_dir, 
                course_id, 
                file.filename
            )
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            
            content = await file.read()
            with open(file_path, "wb") as f:
                f.write(content)
            
            # 处理PDF

            """
            pages: Dict[int, Dict[str, Any]] = {
                "page": page_num,
                "content": "text_content",
                "images": null
            }
            """
            text_content = await self.pdf_processor.extract_pdf_content(file_path, is_ocr=False)
            
            # 分块
            chunks = self.text_splitter.split_text(
                text_content,
                metadata={"source": file.filename}
            )
            
            # 添加到知识库
            documents = [
                {
                    "content": chunk["content"],
                    "metadata": chunk["metadata"]
                }
                for chunk in chunks
            ]
            
            count = await agent.add_documents(documents)
            
            course_service.add_course_material(
                course_id=course["id"],
                file_name=file.filename,
                file_path=file_path,
                chunk_count=count,
                status="ready",
            )

            processed_files.append(file.filename)
            total_chunks += count
        
        return {
            "processed_files": processed_files,
            "total_chunks": total_chunks
        }
    
    async def remove_course(self, course_id: str) -> bool:
        """删除课程"""
        agent = self.agents.get(course_id)
        if not agent:
            return False
        
        # 清空知识库
        await agent.clear_knowledge_base()
        
        # 删除Agent
        await agent.shutdown()
        del self.agents[course_id]
        
        # 删除PDF文件（可选）
        course_pdf_dir = os.path.join(settings.pdf_storage_dir, course_id)
        if os.path.exists(course_pdf_dir):
            import shutil
            shutil.rmtree(course_pdf_dir)

        course_record = course_service.get_course_by_code(course_id)
        if course_record:
            course_service.delete_course(course_record["id"])

        return True
    
    async def perform_answer_task(
        self, 
        task_id: str, 
        course_id: str, 
        question: str,
        history: Optional[List] = None
    ) -> None:
        """处理异步任务"""
        try:
            agent = self.agents.get(course_id)
            if not agent:
                self._task_results[task_id] = {"error": f"未找到课程 {course_id}"}
                return
            
            # 转换历史格式
            history_messages = []
            if history:
                for msg in history:
                    if isinstance(msg, dict):
                        history_messages.append(
                            {"role": msg.get("role", "user"), "content": msg.get("content", "")}
                        )
                    else:
                        history_messages.append({"role": msg.role, "content": msg.content})

            result = await agent.answer(question, history_messages=history_messages)
            self._task_results[task_id] = result
            
        except Exception as e:
            self._task_results[task_id] = {"error": str(e)}
    
    async def get_task_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取异步任务结果"""
        return self._task_results.get(task_id)
    
    def switch_llm_provider(self, provider: str) -> None:
        """切换LLM提供商"""
        self.llm_adapter = get_llm_adapter(provider)
        self.llm_provider = provider
        
        # 更新所有Agent的LLM适配器
        for agent in self.agents.values():
            agent.llm = self.llm_adapter

    async def process_async_task(
        self,
        task_id: str,
        course_id: str,
        question: str,
        history: Optional[List] = None
    ) -> None:
        """兼容原接口名称"""
        await self.perform_answer_task(
            task_id=task_id,
            course_id=course_id,
            question=question,
            history=history,
        )
    
    async def shutdown(self) -> None:
        """关闭管理器"""
        # 关闭所有Agent
        for agent in self.agents.values():
            await agent.shutdown()
        self.agents.clear()
        
        # 关闭向量存储
        if self.vector_store:
            await self.vector_store.close()

if __name__ == "__main__":

    agent_manager = AgentManager()
    asyncio.run(agent_manager.initialize())

    ################### Add Course Materials Test ###################

    # asyncio.run(agent_manager.add_course_materials(
    #     course_id="0",
    #     course_name="Computer Science",
    #     files=[UploadFile(file=open("F:/Study/毕设/data/pdfs/深入浅出计算机组成原理.pdf", "rb"), filename="深入浅出计算机组成原理.pdf")]
    # ))

    ################### Answer Question Test ###################

    asyncio.run(agent_manager.perform_answer_task(
        task_id="1",
        course_id="0",
        question="GOT是什么？里面的内容是怎么得来的？",
        history=None
    ))
    print(asyncio.run(agent_manager.get_task_result("1")))