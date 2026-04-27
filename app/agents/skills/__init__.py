"""
app.agents.skills 包

提供 skill 注册机制：
  - Skill          : 单个 skill 的数据类（name, description, body）
  - SkillRegistry  : 注册表（register / skill / decorator）
  - make_load_skill_tool  : 创建内建 load_skill Tool 实例
  - LOAD_SKILL_TOOL_NAME  : 内建工具的标准名称常量
"""

from app.agents.skills.skill import Skill
from app.agents.skills.registry import SkillRegistry
from app.agents.skills.builtin import make_load_skill_tool, LOAD_SKILL_TOOL_NAME

__all__ = [
    "Skill",
    "SkillRegistry",
    "make_load_skill_tool",
    "LOAD_SKILL_TOOL_NAME",
]
