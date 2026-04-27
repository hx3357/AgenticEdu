"""
内建 skill 工具工厂

make_load_skill_tool(skill_registry) -> Tool

创建 load_skill 工具，供 ToolRegistry 注册：
  - LLM 通过 tool_call 调用 load_skill(name="xxx")
  - ToolRegistry.invoke 执行后返回 skill body 字符串
  - ReactRunner 将返回值写入 ToolReturnBlock，LLM 下一轮可读到完整 skill 内容
"""

import logging
from typing import TYPE_CHECKING

from app.agents.tools.tool import Tool

if TYPE_CHECKING:
    from app.agents.skills.registry import SkillRegistry

logger = logging.getLogger(__name__)

# load_skill 工具的标准名称，供 prompt 注入与调用匹配使用
LOAD_SKILL_TOOL_NAME = "load_skill"


def make_load_skill_tool(skill_registry: "SkillRegistry") -> Tool:
    """
    工厂：基于给定 SkillRegistry 创建 load_skill Tool 实例。

    调用参数：name: str（skill 名称）
    返回值：  skill body 字符串（失败时返回错误描述）
    """

    def load_skill(name: str) -> str:
        """加载指定 skill 的完整内容到上下文窗口"""
        skill = skill_registry.get(name)
        if skill is None:
            available = ", ".join(s.name for s in skill_registry.list()) or "（无）"
            msg = f"skill '{name}' 未找到。可用 skill：{available}"
            logger.warning("load_skill: %s", msg)
            return msg
        logger.info("load_skill: 加载 skill '%s'，body 长度=%d", name, len(skill.body))
        return skill.body

    return Tool(
        name=LOAD_SKILL_TOOL_NAME,
        description=(
            "加载指定 skill 的完整说明到当前上下文。"
            "当你判断需要某个 skill 来完成任务时，先调用此工具获取 skill 内容，再按内容执行。"
        ),
        func=load_skill,
        parameters_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "要加载的 skill 名称",
                }
            },
            "required": ["name"],
        },
    )
