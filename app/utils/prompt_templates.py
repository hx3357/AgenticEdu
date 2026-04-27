"""
Prompt模板管理
定义各种场景下的Prompt模板
"""

import json
from typing import List, Dict, Any, Optional, Tuple

from app.config import settings


class PromptTemplates:
    """Prompt模板类"""
    
    # 基础问答Prompt
    QA_SYSTEM_PROMPT = """
                    你是一个专业的{course_name}课程教学助手。你的任务是基于提供的教材内容，准确、清晰地回答学生的问题。

                    请遵循以下原则：
                    1. 只基于提供的参考内容回答问题，不要编造信息
                    2. 如果参考内容中没有相关信息，请诚实地说明
                    3. 使用清晰、易懂的语言解释概念
                    4. 适当引用教材内容，帮助学生理解
                    5. 如果问题涉及多个知识点，请分点回答
                    6. 对于复杂概念，可以举例说明

                    注意回答的问题内容不包含“根据提供的参考内容”，“以上回答全部基于提供的参考内容，未添加外部信息”等字样，直接回答问题，
                    不要添加任何解释。
                    """

    QA_USER_PROMPT = """参考内容：
{context}

---

学生问题：{question}

请基于以上参考内容回答问题。"""

    # 带历史的问答Prompt
    QA_WITH_HISTORY_PROMPT = """你是一个专业的{course_name}课程教学助手。

以下是之前的对话历史：
{history}

---

参考内容：
{context}

---

学生的新问题：{question}

请基于参考内容和对话历史回答问题。如果新问题与之前的对话相关，请考虑上下文。"""

    # 无法回答时的Prompt
    NO_CONTEXT_PROMPT = """抱歉，我在当前课程的教材中没有找到与您问题直接相关的内容。

您的问题是：{question}

可能的原因：
1. 这个问题超出了本课程教材的范围
2. 问题的表述方式与教材内容不太匹配

建议：
- 尝试用不同的方式描述您的问题
- 明确您想了解的具体概念或知识点
- 参考课程目录确认这个话题是否在本课程范围内

如果您有其他问题，欢迎继续提问！"""

    @classmethod
    def _build_course_meta(
        cls,
        course_name: str,
        course_description: str = "",
        semester: str = "",
        class_time: str = "",
        department: str = "",
    ) -> str:
        """将课程元信息格式化为结构化文本块，供 system prompt 使用"""
        lines = [f"课程标题：{course_name}"]
        if semester:
            lines.append(f"学期：{semester}")
        if class_time:
            lines.append(f"上课时间：{class_time}")
        if department:
            lines.append(f"院系：{department}")
        desc = course_description.strip()
        if desc:
            lines.append(f"课程描述：{desc}")
        return "\n".join(lines)

    @classmethod
    def build_system_prompt(
        cls,
        course_name: str,
        course_description: str = "",
        semester: str = "",
        class_time: str = "",
        department: str = "",
    ) -> str:
        """构建课程级 system prompt"""
        course_meta = cls._build_course_meta(
            course_name=course_name,
            course_description=course_description,
            semester=semester,
            class_time=class_time,
            department=department,
        )
        return (
            settings.assistant_role_prompt.format(course_meta=course_meta)
            + f"\n\n回答每条问题时，遵循如下的指示：{settings.retrieval_instruction_prompt}\n\n"
        )

    @classmethod
    def build_retrieval_user_prompt(
        cls,
        question: str,
        context: List[Dict[str, Any]],
    ) -> str:
        """构建检索增强后的用户输入"""
        context_str = cls._format_context(context)
        if not context_str.strip():
            return settings.no_context_reply_template.format(question=question)
        return (
            f"参考内容：\n{context_str}\n\n"
            f"用户问题：{question}"
        )

    @classmethod
    def build_chat_messages(
        cls,
        question: str,
        context: List[Dict[str, Any]],
        system_prompt: str = "",
        history_messages: Optional[List[Dict[str, str]]] = None,
    ) -> List[Dict[str, str]]:
        """构建结构化消息，优先用于 chat(messages)"""
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt}
        ]
        if history_messages:
            messages.extend(history_messages)
        messages.append(
            {
                "role": "user",
                "content": cls.build_retrieval_user_prompt(question=question, context=context),
            }
        )
        return messages

    @classmethod
    def build_qa_prompt(
        cls,
        question: str,
        context: List[Dict[str, Any]],
        course_name: str,
        history: Optional[List[Tuple[str, str]]] = None
    ) -> str:
        """
        构建问答Prompt
        
        Args:
            question: 用户问题
            context: 检索到的相关文档 [{"content": str, "metadata": dict, "score": float}, ...]
            course_name: 课程名称
            history: 对话历史 [(role, content), ...]
        
        Returns:
            完整的Prompt字符串
        """
        # 格式化上下文
        context_str = cls._format_context(context)
        
        # 如果没有找到相关内容
        if not context_str.strip():
            return cls.NO_CONTEXT_PROMPT.format(question=question)
        
        # 构建Prompt
        if history:
            # 有对话历史
            history_str = cls._format_history(history)
            return cls.QA_WITH_HISTORY_PROMPT.format(
                course_name=course_name,
                history=history_str,
                context=context_str,
                question=question
            )
        else:
            # 无对话历史
            system_prompt = cls.QA_SYSTEM_PROMPT.format(course_name=course_name)
            user_prompt = cls.QA_USER_PROMPT.format(
                context=context_str,
                question=question
            )
            return f"{system_prompt}\n\n{user_prompt}"
    
    @classmethod
    def _format_context(cls, context: List[Dict[str, Any]]) -> str:
        """格式化检索到的上下文"""
        if not context:
            return ""
        
        formatted_parts = []
        for i, doc in enumerate(context, 1):
            content = doc.get("content", "")
            metadata = doc.get("metadata", {})
            
            # 提取来源信息
            source = metadata.get("source", "未知来源")
            page = metadata.get("page", "")
            
            source_info = f"【来源: {source}"
            if page:
                source_info += f", 第{page}页"
            source_info += "】"
            
            formatted_parts.append(f"[{i}] {source_info}\n{content}")
        
        return "\n\n".join(formatted_parts)
    
    @classmethod
    def _format_history(cls, history: List[Tuple[str, str]]) -> str:
        """格式化对话历史"""
        if not history:
            return ""
        
        formatted_parts = []
        for role, content in history:
            if role == "user":
                formatted_parts.append(f"学生: {content}")
            else:
                formatted_parts.append(f"助手: {content}")
        
        return "\n".join(formatted_parts)
    
    @classmethod
    def build_react_system_prompt(
        cls,
        base_system_prompt: str,
        tool_schemas: List[Dict[str, Any]],
        skill_descriptions: str = "",
        protocol_prompt: str = "",
    ) -> str:
        """
        在 base_system_prompt 基础上追加工具声明、skill 列表和输出协议，
        构建完整的 ReAct system prompt。

        Args:
            base_system_prompt:   原有课程/角色 system prompt
            tool_schemas:         OpenAI tools 格式的 schema 列表（来自 ToolRegistry）
            skill_descriptions:   SkillRegistry.list_descriptions() 输出（多行 "- name: desc"）
            protocol_prompt:      输出协议说明，默认取 settings.react_output_protocol_prompt

        Returns:
            完整的 ReAct system prompt 字符串
        """
        if not protocol_prompt:
            protocol_prompt = settings.react_output_protocol_prompt

        parts = [base_system_prompt.rstrip()]

        # 工具声明区段
        if tool_schemas:
            schemas_json = json.dumps(tool_schemas, ensure_ascii=False, indent=2)
            parts.append(
                f"{settings.react_tool_section_header}\n"
                f"以下工具可在解答过程中按需调用：\n"
                f"```json\n{schemas_json}\n```"
            )

        # Skill 列表区段（仅 description，不含 body）
        if skill_descriptions.strip():
            parts.append(
                f"{settings.react_skill_section_header}\n"
                f"以下 skills 可通过 load_skill 工具加载：\n"
                f"{skill_descriptions}"
            )

        # 输出协议区段
        parts.append(protocol_prompt)

        return "\n\n".join(parts)

    @classmethod
    def build_summary_prompt(cls, text: str, max_length: int = 200) -> str:
        """
        构建摘要生成Prompt
        
        Args:
            text: 要摘要的文本
            max_length: 摘要最大长度
        
        Returns:
            Prompt字符串
        """
        return f"""请对以下内容生成一个简洁的摘要，不超过{max_length}字：

{text}

摘要："""

    @classmethod
    def build_keyword_extraction_prompt(cls, text: str, num_keywords: int = 5) -> str:
        """
        构建关键词提取Prompt
        
        Args:
            text: 要提取关键词的文本
            num_keywords: 关键词数量
        
        Returns:
            Prompt字符串
        """
        return f"""请从以下文本中提取{num_keywords}个最重要的关键词或短语，用逗号分隔：

{text}

关键词："""

    @classmethod
    def build_question_rewrite_prompt(
        cls, 
        question: str, 
        history: Optional[List[Tuple[str, str]]] = None
    ) -> str:
        """
        构建问题改写Prompt（用于多轮对话中理解指代）
        
        Args:
            question: 当前问题
            history: 对话历史
        
        Returns:
            Prompt字符串
        """
        if not history:
            return question
        
        history_str = cls._format_history(history[-3:])  # 只取最近3轮
        
        return f"""基于以下对话历史，将用户的新问题改写成一个独立、完整的问题。

对话历史：
{history_str}

用户新问题：{question}

改写后的完整问题："""

