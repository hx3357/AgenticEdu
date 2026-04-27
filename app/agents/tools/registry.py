"""
ToolRegistry

统一管理所有注册的工具，提供：
  - register(tool)                     : 注册 Tool 实例
  - tool(name, description, ...)       : 装饰器，将函数包装为 Tool 并注册
  - get(name) -> Optional[Tool]        : 按名称查找
  - list() -> List[Tool]               : 列出所有工具
  - to_openai_schemas() -> List[dict]  : 输出 OpenAI tools 参数列表
  - async invoke(name, arguments)      : 调用工具，统一处理同步/异步

invoke 返回值结构：
  {"result": <any>, "is_error": False}   成功
  {"result": <str>, "is_error": True}    失败
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional

from app.agents.tools.tool import Tool, _infer_parameters_schema

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册表"""

    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    # ------------------------------------------------------------------
    # 注册
    # ------------------------------------------------------------------

    def register(self, tool_instance: Tool) -> Tool:
        """注册一个 Tool 实例（同名覆盖，日志 warning）"""
        if tool_instance.name in self._tools:
            logger.warning(
                "ToolRegistry: 工具 '%s' 已存在，覆盖注册", tool_instance.name
            )
        self._tools[tool_instance.name] = tool_instance
        logger.debug("ToolRegistry: 注册工具 '%s'", tool_instance.name)
        return tool_instance

    def tool(
        self,
        name: Optional[str] = None,
        description: str = "",
        parameters_schema: Optional[Dict[str, Any]] = None,
        show_call_details: bool = True,
    ) -> Callable:
        """
        装饰器：将函数包装为 Tool 并自动注册。

        用法一（不带参数）：
            @registry.tool
            def my_func(x: int) -> str: ...

        用法二（带配置）：
            @registry.tool(name="my_tool", description="...")
            def my_func(x: int) -> str: ...
        """
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__
            tool_desc = description or (func.__doc__ or "").strip()
            tool_instance = Tool(
                name=tool_name,
                description=tool_desc,
                func=func,
                parameters_schema=parameters_schema,
                show_call_details=show_call_details,
            )
            self.register(tool_instance)
            return func

        # 支持 @registry.tool（无括号）调用
        if callable(name):
            func = name
            name = None  # type: ignore[assignment]
            return decorator(func)

        return decorator

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def list(self) -> List[Tool]:
        return list(self._tools.values())

    def to_openai_schemas(self) -> List[Dict[str, Any]]:
        """返回适合直接传入 OpenAI tools 参数的 list"""
        return [t.to_openai_schema() for t in self._tools.values()]

    # ------------------------------------------------------------------
    # 调用
    # ------------------------------------------------------------------

    async def invoke(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        调用指定工具，统一处理同步/异步。

        Returns:
            {"result": <any>, "is_error": False}  成功
            {"result": <str>, "is_error": True}   工具未找到 / 执行异常
        """
        tool_instance = self._tools.get(name)
        if tool_instance is None:
            msg = f"工具 '{name}' 未注册"
            logger.warning("ToolRegistry.invoke: %s", msg)
            return {"result": msg, "is_error": True}

        logger.info(
            "ToolRegistry.invoke: 调用工具 '%s'，参数=%s", name, arguments
        )
        try:
            if tool_instance.is_async:
                result = await tool_instance.func(**arguments)
            else:
                result = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: tool_instance.func(**arguments)
                )
            logger.debug(
                "ToolRegistry.invoke: 工具 '%s' 返回，结果长度=%s",
                name,
                len(str(result)) if result is not None else 0,
            )
            return {"result": result, "is_error": False}
        except Exception as exc:
            logger.warning(
                "ToolRegistry.invoke: 工具 '%s' 执行异常: %s", name, exc
            )
            return {"result": str(exc), "is_error": True}
