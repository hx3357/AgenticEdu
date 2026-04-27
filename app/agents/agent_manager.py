"""
Agent管理器
负责创建、管理和调度所有课程Agent
"""

import os
import logging
import asyncio
from typing import Optional, List, Dict, Any
from fastapi import UploadFile

from app.config import settings
from app.agents.context import DbContextManager
from app.agents.harness_agent import HarnessAgent
from app.agents.memory_course_agent_factory import MemoryCourseAgentFactory
from app.agents.tools.registry import ToolRegistry
from app.agents.tools.builtin import make_present_quiz_tool, make_search_questions_tool
from app.agents.skills.registry import SkillRegistry
from app.agents.skills.builtin import make_load_skill_tool
from app.llm import get_llm_adapter
from app.utils.prompt_templates import PromptTemplates
from app.knowledge.vector_store import get_vector_store
from app.knowledge.material.text_splitter import TextSplitter
from app.knowledge.material.file_processors import (
    FileProcessorManager,
    UnsupportedFileTypeError,
    PdfFileProcessor,
    PlainTextFileProcessor,
)
from app.services.course_service import course_service
from app.services.session_service import session_service as _session_service
from app.knowledge.questionbank.question_bank_service import question_bank_service as _question_bank_service

logger = logging.getLogger(__name__)

class AgentManager:
    """
    Agent Manager Class
    Manage all agents and their interactions
    Agent data is stored in the vector database
    """
    
    def __init__(self):
        self.agents: Dict[str, HarnessAgent] = {}
        self.llm_adapter = None
        self.vector_store = None
        self.memory_agent_factory: Optional[MemoryCourseAgentFactory] = None
        self.file_processor_manager = FileProcessorManager(
            text_splitter=TextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            ),
            processor_classes=[PdfFileProcessor, PlainTextFileProcessor],
        )
        
        # 异步任务结果缓存（生产环境应使用Redis）
        self._task_results: Dict[str, Any] = {}
        
        self.llm_provider = settings.default_llm_provider
        self.vector_db_type = settings.vector_db_type

        # 共享工具/skill 注册表（所有课程 Agent 共享；load_skill 在 initialize 后注册）
        self.skill_registry: SkillRegistry = SkillRegistry()
        self.tool_registry: ToolRegistry = ToolRegistry()
    
    async def initialize(self) -> None:
        """初始化管理器"""
        # 初始化LLM适配器
        self.llm_adapter = get_llm_adapter(settings.default_llm_provider)
        
        # 初始化向量存储
        self.vector_store = await get_vector_store()

        # 初始化内存 Agent 工厂（供临时 agent 场景共享，如题库元信息补全）
        self.memory_agent_factory = MemoryCourseAgentFactory(
            llm_adapter=self.llm_adapter,
            vector_store=self.vector_store,
        )

        # 注册内建 load_skill 工具（依赖 skill_registry 已构造完成）
        load_skill_tool = make_load_skill_tool(self.skill_registry)
        self.tool_registry.register(load_skill_tool)
        logger.debug("AgentManager: 内建 load_skill 工具已注册到共享 ToolRegistry")

        # 确保存储目录存在
        os.makedirs(settings.pdf_storage_dir, exist_ok=True)
        os.makedirs(settings.chroma_persist_dir, exist_ok=True)
        
        # 加载已存在的课程
        await self._load_existing_courses()
    
    async def _load_existing_courses(self) -> None:
        """加载已存在的课程（优先从数据库恢复）"""
        courses = course_service.list_courses()
        for course in courses:
            await self.create_course_agent(
                course_id=course["course_code"],
                course_name=course["course_name"],
                course_description=course.get("description", ""),
                semester=course.get("semester", ""),
                class_time=course.get("class_time", ""),
                department=course.get("department", ""),
            )

    async def create_course_agent(
        self,
        course_id: str,
        course_name: str,
        course_description: str = "",
        semester: str = "",
        class_time: str = "",
        department: str = "",
    ) -> HarnessAgent:
        """
        创建课程专属的 ReinsAgent（使用数据库持久化的 DbContextManager）。

        负责在内部完成课程元信息 → system_prompt 与 collection_name 的拼装，
        然后将仅含通用参数的 ReinsAgent 实例注册到 self.agents。
        每个 Agent 独享一个 DbContextManager 实例，其内部按 session_id 哈希缓存
        Context，与其他课程互不影响。
        """
        system_prompt = PromptTemplates.build_system_prompt(
            course_name=course_name,
            course_description=course_description,
            semester=semester,
            class_time=class_time,
            department=department,
        )
        collection_name = f"{settings.vector_collection_course_prefix}{course_id}"
        context_manager = DbContextManager(session_service=_session_service)

        # 每个课程拥有独立的 ToolRegistry：
        #   - 共享工具（load_skill）从全局 SkillRegistry 重新绑定
        #   - 课程专属工具（search_questions）绑定本课程 course_id
        course_tool_registry = ToolRegistry()
        course_tool_registry.register(make_load_skill_tool(self.skill_registry))
        # course_tool_registry.register(
        #     make_search_questions_tool(
        #         question_bank_service=_question_bank_service,
        #         vector_store=self.vector_store,
        #         course_code=course_id,
        #     )
        # )
        course_tool_registry.register(
            make_present_quiz_tool(
                question_bank_service=_question_bank_service,
                vector_store=self.vector_store,
                course_code=course_id,
            )
        )
        logger.debug(
            "create_course_agent: course=%s 课程 ToolRegistry 工具数=%d",
            course_id,
            len(course_tool_registry.list()),
        )

        agent = HarnessAgent(
            agent_id=course_id,
            name=course_name,
            system_prompt=system_prompt,
            llm_adapter=self.llm_adapter,
            vector_store=self.vector_store,
            context_manager=context_manager,
            collection_name=collection_name,
            retrieval_top_k=settings.retrieval_top_k,
            tool_registry=course_tool_registry,
            skill_registry=self.skill_registry,
        )
        await agent.initialize()
        self.agents[course_id] = agent
        return agent

    async def get_agent(self, course_id: str) -> Optional[HarnessAgent]:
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
            # 未建立题库或题库内题目数为 0
            db_course_id = course_record.get("id")
            if db_course_id is not None:
                if not _question_bank_service.has_bank(int(db_course_id)):
                    flags.append(settings.course_status_no_question_bank)
                else:
                    meta = _question_bank_service.get_meta(int(db_course_id))
                    qn = (meta or {}).get("question_count", 0) or 0
                    if qn == 0:
                        flags.append(settings.course_status_no_question_bank)

            courses.append({
                "course_id": course_id,
                "course_name": agent.name,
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
            await self.create_course_agent(
                course_id=course_id,
                course_name=course_name,
                course_description=description,
                semester=semester,
                class_time=class_time,
                department=department,
            )
        else:
            agent.name = course_name
            agent.system_prompt = PromptTemplates.build_system_prompt(
                course_name=course_name,
                course_description=description,
                semester=semester,
                class_time=class_time,
                department=department,
            )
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
            files: 上传的教材文件列表（支持 PDF / TXT / MD 等已注册格式）
        
        Returns:
            处理结果信息
        """

        logger.info(f"添加课程教材: {course_id}, {course_name}, {files}")

        course = course_service.get_course_by_code(course_id)
        if not course:
            raise ValueError(f"课程 {course_id} 不存在，请先创建课程")

        # 确保Agent存在
        agent = self.agents.get(course_id)
        if not agent:
            agent = await self.create_course_agent(
                course_id=course_id,
                course_name=course_name,
                course_description=course.get("description", ""),
                semester=course.get("semester", ""),
                class_time=course.get("class_time", ""),
                department=course.get("department", ""),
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
            logger.info(f"保存文件: {file_path}")
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            
            content = await file.read()
            with open(file_path, "wb") as f:
                f.write(content)
            
            # 处理文件：按格式路由到对应处理器，返回分块结果

            """
            pages: Dict[int, Dict[str, Any]] = {
                "page": page_num,
                "content": "text_content",
                "images": null
            }
            """
            chunks = await self.file_processor_manager.process(
                file_path=file_path,
                source_name=file.filename,
            )
            logger.info(f"处理文件: {file_path}")
            # 添加到知识库
            documents = [
                {
                    "content": chunk["content"],
                    "metadata": chunk["metadata"]
                }
                for chunk in chunks
            ]
            logger.info(f"添加到知识库: {documents}")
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
        
        logger.info(f"添加课程教材完成: {processed_files}, {total_chunks}")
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
        session_id: int,
        question: str,
    ) -> None:
        """处理异步任务（后台任务，结果缓存到 _task_results）"""
        try:
            agent = self.agents.get(course_id)
            if not agent:
                self._task_results[task_id] = {"error": f"未找到课程 {course_id}"}
                return

            answer_block = await agent.ask(session_id=session_id, question=question)
            self._task_results[task_id] = answer_block.to_dict()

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
        session_id: int,
        question: str,
    ) -> None:
        """兼容原接口名称"""
        await self.perform_answer_task(
            task_id=task_id,
            course_id=course_id,
            session_id=session_id,
            question=question,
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