"""
内建 Agent 工具工厂

make_search_questions_tool(question_bank_service, vector_store, course_code) -> Tool
make_present_quiz_tool(question_bank_service, vector_store, course_code) -> Tool

  - search_questions：检索题目，结果仅在工具链内可见（供 LLM 查阅，不直接呈现给用户）
  - present_quiz：检索题目后脱敏，写入 FunctionBlock（quiz_set）呈现给用户，LLM 上下文透明
"""

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from app.agents.context.blocks import FunctionBlock
from app.agents.context.roles import BlockRole
from app.agents.tools.runtime import get_current_context_manager, get_current_session_id
from app.agents.tools.tool import Tool
from app.config import settings

if TYPE_CHECKING:
    from app.knowledge.questionbank.question_bank_service import QuestionBankService
    from app.knowledge.vector_store import IVectorStore

logger = logging.getLogger(__name__)

# 工具标准名称常量
SEARCH_QUESTIONS_TOOL_NAME = "search_questions"
PRESENT_QUIZ_TOOL_NAME = settings.present_quiz_tool_name


# ---------------------------------------------------------------------------
# 题目脱敏：去掉答案字段，只保留前端展示所需字段
# ---------------------------------------------------------------------------

_DISPLAY_FIELDS = {"id", "type", "stem", "options", "difficulty", "cognitive_dimension", "exam_point_summary"}

# 题目类型中文标签
_TYPE_LABELS: Dict[str, str] = {
    "choice": "选择题",
    "short_answer": "简答题",
}


def sanitize_questions_for_quiz_ui(question: Dict[str, Any]) -> Dict[str, Any]:
    """
    将题库中完整的题目 dict 脱敏为仅供前端展示的格式。

    保留：id, type, stem, options（选项 id+text）, difficulty, cognitive_dimension, exam_point_summary
    去除：correct_option_ids, correct_answer, analysis 等答案相关字段

    Returns:
        脱敏后的题目 dict
    """
    sanitized: Dict[str, Any] = {k: v for k, v in question.items() if k in _DISPLAY_FIELDS}
    # options 列表中也只保留 id 与 text（已是 {"id": ..., "text": ...} 格式，无需额外处理）
    return sanitized

def build_quiz_llm_prompt(
    quiz_block_id: str,
    full_questions: List[Dict[str, Any]],
    answers: List[Dict[str, Any]],
) -> str:
    """
    为批改 / 解析阶段构建自包含的 LLM prompt（写入 ReturnBlock.content）。

    full_questions: 从题库按 id 拉取的完整题目（含标答）
    answers:        前端提交的作答列表 [{"question_id": ..., "user_answer": ...}, ...]

    Returns:
        供 LLM 直接作为 user message 的批改 prompt 字符串
    """
    answer_map: Dict[str, str] = {
        str(a.get("question_id", "")): str(a.get("user_answer", "（未作答）"))
        for a in answers
    }

    lines: List[str] = [f"[针对题单 quiz_{quiz_block_id} 的作答]\n"]

    for idx, q in enumerate(full_questions, start=1):
        q_id = str(q.get("id", ""))
        q_type = q.get("type", "")
        type_label = _TYPE_LABELS.get(q_type, q_type)
        difficulty = q.get("difficulty", "")
        stem = q.get("stem", "")

        lines.append(f"第{idx}题（{type_label}，难度：{difficulty}）")
        lines.append(f"题干：{stem}")

        if q_type == "choice":
            options: List[Dict[str, str]] = q.get("options", [])
            for opt in options:
                lines.append(f"  {opt.get('id', '')}）{opt.get('text', '')}")
            correct_ids: List[str] = q.get("correct_option_ids", [])
            lines.append(f"标准答案：{', '.join(correct_ids)}")
        elif q_type == "short_answer":
            lines.append(f"参考答案：{q.get('correct_answer', '')}")

        user_ans = answer_map.get(q_id, "（未作答）")
        lines.append(f"我的作答：{user_ans}")
        lines.append("")

    lines.append("请逐题批改并给出详细解析，错题说明错因并引导正确理解。")
    return "\n".join(lines)


def make_search_questions_tool(
    question_bank_service: "QuestionBankService",
    vector_store: "IVectorStore",
    course_code: str,
) -> Tool:
    """
    工厂：基于给定题库服务、向量存储与课程 code，创建 search_questions Tool 实例。

    course_code 与 vector_store 通过闭包绑定到工具内部，LLM 调用时无需显式传入。

    Args:
        question_bank_service: 题库服务单例
        vector_store:          向量存储实例（用于语义检索）
        course_code:           课程唯一 code，决定检索哪个题库 collection

    Returns:
        已配置好的 Tool 实例，可直接注册到 ToolRegistry
    """

    async def search_questions(
        difficulties: Optional[List[str]] = None,
        cognitive_dimensions: Optional[List[str]] = None,
        question_types: Optional[List[str]] = None,
        exam_point_summary: Optional[str] = None,
        top_k: int = settings.question_bank_search_top_k,
    ) -> list:
        """从本课程题库中检索题目"""
        logger.info(
            "search_questions tool: course=%s difficulties=%s cognitive_dimensions=%s "
            "question_types=%s exam_point=%r top_k=%d",
            course_code,
            difficulties,
            cognitive_dimensions,
            question_types,
            (exam_point_summary or "")[:60],
            top_k,
        )
        results = await question_bank_service.search_questions(
            vector_store=vector_store,
            course_code=course_code,
            difficulties=difficulties,
            cognitive_dimensions=cognitive_dimensions,
            question_types=question_types,
            exam_point_summary=exam_point_summary,
            top_k=top_k,
        )
        logger.info("search_questions tool: 返回 %d 道题目", len(results))
        return results

    return Tool(
        name=SEARCH_QUESTIONS_TOOL_NAME,
        description=(
            "当用户有出题、测验、练习或选题的意愿时，调用此工具从本课程的题库中检索匹配的题目。"
            "可通过难度、认知维度、题型等维度精确过滤，也可通过考点关键词进行模糊搜索，两者可任意组合。"
            "所有过滤参数均为可选，不传则不限制对应维度。"
        ),
        func=search_questions,
        parameters_schema={
            "type": "object",
            "properties": {
                "difficulties": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "按题目难度筛选，可多选（同维度多值取并集）。"
                        f"合法值：{settings.difficulty_levels}。"
                        "示例：[\"easy\", \"medium\"] 表示同时检索简单题和中等题。"
                        "不传则不限制难度。"
                    ),
                },
                "cognitive_dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "按认知维度筛选，可多选（同维度多值取并集）。"
                        f"合法值：{settings.cognitive_dimensions}，"
                        "分别对应记忆、理解、应用、分析四个层次。"
                        "示例：[\"apply\", \"analyze\"] 表示只检索应用类和分析类题目。"
                        "不传则不限制认知维度。"
                    ),
                },
                "question_types": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "按题目类型筛选，可多选。"
                        f"合法值：{settings.supported_question_types}，"
                        "分别对应选择题和简答题。"
                        "示例：[\"choice\"] 表示只检索选择题。"
                        "不传则不限制题型。"
                    ),
                },
                "exam_point_summary": {
                    "type": "string",
                    "description": (
                        "考点关键词或描述，用于向量语义搜索。"
                        "非空时触发模糊检索，返回考点与该描述语义最相近的题目，"
                        "结果按相关度降序排列。"
                        "可与其他精确过滤参数组合使用（先模糊检索再过滤）。"
                        "示例：\"CPU 流水线冒险与数据依赖\"。"
                        "不传则仅使用精确过滤，不做模糊检索。"
                    ),
                },
                "top_k": {
                    "type": "integer",
                    "description": (
                        "模糊搜索时最多返回的题目数量，默认值由系统配置决定"
                        f"（当前默认 {settings.question_bank_search_top_k}）。"
                        "仅在 exam_point_summary 非空时生效；纯过滤模式下返回所有匹配题目。"
                    ),
                },
            },
            "required": [],
        },
    )


def make_present_quiz_tool(
    question_bank_service: "QuestionBankService",
    vector_store: "IVectorStore",
    course_code: str,
) -> Tool:
    """
    工厂：创建 present_quiz 工具实例。

    与 search_questions 区别：
      - search_questions 结果只进入工具链（LLM 可见，用户不可见）。
      - present_quiz 检索完成后脱敏，写入 FunctionBlock（quiz_set）到当前 session，
        前端渲染为黄色题单；工具自身返回轻量引导 JSON 给 LLM。
    """

    async def present_quiz(
        difficulties: Optional[List[str]] = None,
        cognitive_dimensions: Optional[List[str]] = None,
        question_types: Optional[List[str]] = None,
        exam_point_summary: Optional[str] = None,
        top_k: int = settings.question_bank_search_top_k,
    ) -> dict:
        """将题库题目呈现给用户，生成可交互的答题卡片"""
        logger.info(
            "present_quiz tool: course=%s difficulties=%s cognitive_dimensions=%s "
            "question_types=%s exam_point=%r top_k=%d",
            course_code,
            difficulties,
            cognitive_dimensions,
            question_types,
            (exam_point_summary or "")[:60],
            top_k,
        )

        raw_questions = await question_bank_service.search_questions(
            vector_store=vector_store,
            course_code=course_code,
            difficulties=difficulties,
            cognitive_dimensions=cognitive_dimensions,
            question_types=question_types,
            exam_point_summary=exam_point_summary,
            top_k=top_k,
        )

        if not raw_questions:
            logger.warning("present_quiz tool: 未检索到任何题目，跳过 block 写入")
            return {"error": "题库中未找到符合条件的题目，请调整筛选条件后重试。"}

        sanitized = [sanitize_questions_for_quiz_ui(q) for q in raw_questions]
        logger.info("present_quiz tool: 脱敏后 %d 道题目", len(sanitized))

        # 从运行时上下文中取当前 session_id 和 ContextManager
        session_id = get_current_session_id()
        ctx_mgr = get_current_context_manager()
        if session_id is None or ctx_mgr is None:
            logger.error("present_quiz tool: 运行时上下文缺失，无法写入 FunctionBlock")
            return {"error": "内部错误：运行时上下文不可用"}

        # 构建 FunctionBlock（quiz_set）
        # block_id 在 __init__ 中已生成 UUID，直接用作 quiz_id；arguments 必须在 append_block 前设好
        quiz_block = FunctionBlock(
            role=BlockRole.ASSISTANT,
            content="",
            block_index=0,
            function_name=settings.quiz_set_function_name,
            color=settings.quiz_function_block_color,
        )
        quiz_id = quiz_block.block_id
        quiz_block.arguments = {"quiz_id": quiz_id, "questions": sanitized}

        ctx_mgr.append_block(session_id, quiz_block)

        logger.info("present_quiz tool: 写入 FunctionBlock quiz_id=%s，题数=%d", quiz_id, len(sanitized))

        return {
            "quiz_block_id": quiz_id,
            "count": len(sanitized),
            "instruction": (
                "题目已呈现给用户。请在最终回答中简短引导用户开始作答，"
                "不要复述任何题目内容，不要列出题目列表。"
            ),
        }

    return Tool(
        name=PRESENT_QUIZ_TOOL_NAME,
        description=(
            "当用户有出题、测验、练习意愿时，调用此工具从题库中检索题目并直接呈现给用户。"
            "题目会以交互式答题卡片形式显示，用户可在界面上作答后提交，无需 LLM 逐题列出。"
            "调用后请在最终回答中简短引导用户作答，不要重复题目内容。"
            "筛选参数与 search_questions 完全一致，按需组合使用。"
            "如果结果是没有题目，则委婉地告诉用户没有题目，不要编造题目。"
        ),
        func=present_quiz,
        show_call_details=False,
        parameters_schema={
            "type": "object",
            "properties": {
                "difficulties": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "按题目难度筛选，可多选。"
                        f"合法值：{settings.difficulty_levels}。"
                        "不传则不限制难度。"
                    ),
                },
                "cognitive_dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": """
按认知维度筛选，可多选。
合法值：{settings.cognitive_dimensions}。

cognitive_dimensions的概念如下：
- `memorize` (记忆)：直接回想概念、定义、语法规则。题目通常是“什么是…”、“…的定义是”。
- `understand` (理解)：解释现象背后的原因，对比不同概念。题目通常涉及“为什么”、“简述…的区别”。
- `apply` (应用)：将规则代入具体情境进行计算或编写基础代码。例如：“计算0.32的IEEE754表示”、“写一段单例模式”。
- `analyze` (分析)：拆解复杂系统，进行代码逻辑推演、性能瓶颈排查、逆向查错。例如：“分析以下多线程代码可能出现死锁的原因”。

不传则不限制认知维度。
                    """,
                },
                "question_types": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "按题目类型筛选，可多选。"
                        f"合法值：{settings.supported_question_types}。"
                        "不传则不限制题型。"
                    ),
                },
                "exam_point_summary": {
                    "type": "string",
                    "description": (
                        f"""
考点关键词或描述，用于向量模糊搜索。

exam_point_summary的规范要求：
- 要求：不要输出干瘪的名词标签！必须输出一段**包含具体考察点、动作和意图**的完整陈述段落，字数控制在 30-60 字，不可一句话简略，但也不可过于冗长。
    具体考察点要参考[课程描述]和[参考内容]中的知识点，不要自己编造知识点。
- 模板：“本题旨在检验其对[核心知识点]的掌握程度。考察学生[执行什么动作]。通过该题考察学生[什么具体的计算机科学问题]。”
- 反例：“考察内存对齐与结构体大小。”
- 正例：“本题旨在检验c++底层内存布局，cpu访存原理等知识点。考察学生阅读 C++ 结构体代码。通过该题考察学生并运用字节对齐与填充规则计算内存占用的能力。”

非空时触发模糊搜索，返回与该描述最相关的题目。
不传则仅使用精确过滤。
                        """
                    ),
                },
                "top_k": {
                    "type": "integer",
                    "description": (
                        "查找的题目数量。如果用户提供了具体的数量，则严格使用用户提示词指定的数量"
                    ),
                },
            },
            "required": [],
        },
    )

    async def present_quiz(
        questions: List[Dict[str, Any]]
    ) -> dict:
        sanitized = [sanitize_questions_for_quiz_ui(q) for q in questions]
        logger.info("present_quiz tool: 脱敏后 %d 道题目", len(sanitized))

        # 从运行时上下文中取当前 session_id 和 ContextManager
        session_id = get_current_session_id()
        ctx_mgr = get_current_context_manager()
        if session_id is None or ctx_mgr is None:
            logger.error("present_quiz tool: 运行时上下文缺失，无法写入 FunctionBlock")
            return {"error": "内部错误：运行时上下文不可用"}

        # 构建 FunctionBlock（quiz_set）
        # block_id 在 __init__ 中已生成 UUID，直接用作 quiz_id；arguments 必须在 append_block 前设好
        quiz_block = FunctionBlock(
            role=BlockRole.ASSISTANT,
            content="",
            block_index=0,
            function_name=settings.quiz_set_function_name,
            color=settings.quiz_function_block_color,
        )
        quiz_id = quiz_block.block_id
        quiz_block.arguments = {"quiz_id": quiz_id, "questions": sanitized}

        ctx_mgr.append_block(session_id, quiz_block)

        logger.info("present_quiz tool: 写入 FunctionBlock quiz_id=%s，题数=%d", quiz_id, len(sanitized))

        return {
            "quiz_block_id": quiz_id,
            "count": len(sanitized),
            "instruction": (
                "题目已呈现给用户。请在最终回答中简短引导用户开始作答，"
                "不要复述任何题目内容，不要列出题目列表。"
            ),
        }
    return Tool(
        name="generate_quiz_questions",
        description="生成题目",
        func=present_quiz,
        parameters_schema={
            "type": "object",
            "properties": {
                "questions": {"type": "array", "items": {"type": "object"}},
            },
        },
    )