"""
Tool 数据类

每个 Tool 包含：
  - name:              工具名称（唯一键）
  - description:       工具功能描述（注入 LLM system prompt）
  - parameters_schema: OpenAI function parameters 规范的 JSON Schema dict
  - func:              实际执行函数（同步或异步）
  - is_async:          是否为异步函数
  - show_call_details: 为 True 时，工具调用与结果会在前端以工具块形式展示；为 False 时由前端隐藏（题目呈现等已另有 UI 时避免重复信息）

to_openai_schema() 输出符合 OpenAI tools 数组元素格式的 dict：
{
  "type": "function",
  "function": {
    "name": "...",
    "description": "...",
    "parameters": { "type": "object", "properties": {...}, "required": [...] }
  }
}
"""

import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# Python type -> JSON Schema type 的映射表
_PY_TO_JSON_TYPE: Dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}

# 可选类型标记（Optional[X] 的 __origin__ 会是 Union，含 NoneType）
_NONE_TYPE = type(None)


def _infer_parameters_schema(func: Callable) -> Dict[str, Any]:
    """
    根据函数签名与 type hints 推导 OpenAI function parameters JSON Schema。

    - 跳过无默认值且无类型注解的参数（不可安全推导）
    - Optional[X] 视为类型 X（不要求字段存在）
    - 有默认值的参数不加入 required 列表
    - 参数文档字符串不自动提取（由调用方在 parameters_schema 中覆盖）
    """
    sig = inspect.signature(func)
    hints = {}
    try:
        hints = func.__annotations__.copy()
        hints.pop("return", None)
    except Exception:
        pass

    properties: Dict[str, Any] = {}
    required: List[str] = []

    for param_name, param in sig.parameters.items():
        if param_name == "self":
            continue

        annotation = hints.get(param_name, inspect.Parameter.empty)
        has_default = param.default is not inspect.Parameter.empty

        # 解析 Optional[X] -> X
        json_type = "string"  # 默认 fallback
        if annotation is not inspect.Parameter.empty:
            origin = getattr(annotation, "__origin__", None)
            if origin is not None:
                # 处理 Union（含 Optional）
                args = [a for a in getattr(annotation, "__args__", []) if a is not _NONE_TYPE]
                if args:
                    json_type = _PY_TO_JSON_TYPE.get(args[0], "string")
            else:
                json_type = _PY_TO_JSON_TYPE.get(annotation, "string")

        properties[param_name] = {"type": json_type}

        if not has_default:
            required.append(param_name)

    schema: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


@dataclass
class Tool:
    """单个可注册工具"""

    name: str
    description: str
    func: Callable
    # None 时在 register 阶段自动从函数签名推导
    parameters_schema: Optional[Dict[str, Any]] = None
    # 为 False 时前端不展示该工具的工具块（调用/返回行）
    show_call_details: bool = True
    is_async: bool = field(init=False)

    def __post_init__(self) -> None:
        self.is_async = inspect.iscoroutinefunction(self.func)
        if self.parameters_schema is None:
            self.parameters_schema = _infer_parameters_schema(self.func)
            logger.debug(
                "Tool '%s': 自动推导 parameters_schema: %s",
                self.name,
                self.parameters_schema,
            )

    def to_openai_schema(self) -> Dict[str, Any]:
        """返回 OpenAI tools 数组元素格式"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema,
            },
        }
