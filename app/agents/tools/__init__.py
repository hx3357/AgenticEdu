"""
app.agents.tools 包

提供工具注册机制：
  - Tool                      : 单个工具的数据类
  - ToolRegistry              : 注册表（register / @tool 装饰器 / invoke）
  - make_search_questions_tool : 创建题库检索工具的工厂函数
  - SEARCH_QUESTIONS_TOOL_NAME : 题库检索工具的标准名称常量
  - make_present_quiz_tool     : 创建出题呈现工具的工厂函数
  - PRESENT_QUIZ_TOOL_NAME     : 出题工具的标准名称常量
  - sanitize_questions_for_quiz_ui : 题目脱敏函数（去除答案字段）
"""

from app.agents.tools.tool import Tool
from app.agents.tools.registry import ToolRegistry
from app.agents.tools.builtin import (
    make_search_questions_tool,
    SEARCH_QUESTIONS_TOOL_NAME,
    make_present_quiz_tool,
    PRESENT_QUIZ_TOOL_NAME,
    sanitize_questions_for_quiz_ui,
    build_quiz_llm_prompt,
)

__all__ = [
    "Tool",
    "ToolRegistry",
    "make_search_questions_tool",
    "SEARCH_QUESTIONS_TOOL_NAME",
    "make_present_quiz_tool",
    "PRESENT_QUIZ_TOOL_NAME",
    "sanitize_questions_for_quiz_ui",
    "build_quiz_llm_prompt",
]
