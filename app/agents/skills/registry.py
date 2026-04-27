"""
SkillRegistry

统一管理所有注册的 skill，提供：
  - register(skill)                    : 注册 Skill 实例
  - skill(name, description, body)     : 装饰器（将函数或直接调用注册 skill）
  - get(name) -> Optional[Skill]       : 按名称查找
  - list() -> List[Skill]              : 列出所有 skill
  - list_descriptions() -> str         : 供 system prompt 注入的多行描述文本
"""

import logging
from typing import Callable, Dict, List, Optional

from app.agents.skills.skill import Skill

logger = logging.getLogger(__name__)


class SkillRegistry:
    """Skill 注册表"""

    def __init__(self) -> None:
        self._skills: Dict[str, Skill] = {}

    # ------------------------------------------------------------------
    # 注册
    # ------------------------------------------------------------------

    def register(self, skill_instance: Skill) -> Skill:
        """注册一个 Skill 实例（同名覆盖，日志 warning）"""
        if skill_instance.name in self._skills:
            logger.warning(
                "SkillRegistry: skill '%s' 已存在，覆盖注册", skill_instance.name
            )
        self._skills[skill_instance.name] = skill_instance
        logger.debug("SkillRegistry: 注册 skill '%s'", skill_instance.name)
        return skill_instance

    def skill(
        self,
        name: str,
        description: str,
        body: str,
    ) -> Skill:
        """
        便利注册方法（非装饰器），直接用名称 + description + body 创建并注册。

        用法：
            registry.skill(
                name="math_expert",
                description="提供高中数学解题策略",
                body="你现在是一位数学专家，请...",
            )
        """
        skill_instance = Skill(name=name, description=description, body=body)
        self.register(skill_instance)
        return skill_instance

    def decorator(
        self,
        name: Optional[str] = None,
        description: str = "",
        body: str = "",
    ) -> Callable:
        """
        装饰器：将函数包装为 Skill 并注册（body 取自函数返回值的字符串形式）。

        用法：
            @registry.decorator(name="my_skill", description="...", body="...")
            def _(): pass
        """
        def _decorator(func: Callable) -> Callable:
            skill_name = name or func.__name__
            skill_desc = description or (func.__doc__ or "").strip()
            skill_body = body or (func() or "")
            skill_instance = Skill(
                name=skill_name,
                description=skill_desc,
                body=str(skill_body),
            )
            self.register(skill_instance)
            return func

        return _decorator

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    def get(self, name: str) -> Optional[Skill]:
        return self._skills.get(name)

    def list(self) -> List[Skill]:
        return list(self._skills.values())

    def list_descriptions(self) -> str:
        """
        生成供 system prompt 注入的 skill 描述列表（仅含 name + description）。
        格式：每行 "- <name>: <description>"
        """
        if not self._skills:
            return ""
        lines = [
            f"- {s.name}: {s.description}"
            for s in self._skills.values()
        ]
        return "\n".join(lines)
