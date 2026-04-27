"""
ReAct 响应解析器

LLM 在 ReAct 模式下被要求严格返回以下两种 JSON 之一：

  工具调用：
    {"type": "tool_call", "name": "<tool_name>", "arguments": {...}}

  最终回答：
    {"type": "answer", "content": "<回答文本>"}

parse_react_response(text) 完成以下工作：
  1. 剥离 Markdown 代码栅（```json ... ``` 或 ``` ... ```）
  2. 提取第一个合法 JSON 对象（处理 LLM 在 JSON 前后输出额外文字的情形）
  3. 验证 type 字段并分发到 ToolCallResult / AnswerResult
  4. 任何解析失败均 fallback 到 AnswerResult(content=原始文本)，并记录 warning

解析结果类型：
  - ToolCallResult : type="tool_call", name, arguments
  - AnswerResult   : type="answer", content, parse_failed(bool)
"""

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Union

logger = logging.getLogger(__name__)

# 匹配代码栅的正则（非贪婪）
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)

# 从文本中提取第一个 {...} JSON 对象
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


# ---------------------------------------------------------------------------
# 结果数据类
# ---------------------------------------------------------------------------


@dataclass
class ToolCallResult:
    """LLM 请求调用工具"""

    type: str = "tool_call"
    name: str = ""
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnswerResult:
    """LLM 给出最终回答（或解析失败兜底）"""

    type: str = "answer"
    content: str = ""
    parse_failed: bool = False


ReactParseResult = Union[ToolCallResult, AnswerResult]


# ---------------------------------------------------------------------------
# 解析函数
# ---------------------------------------------------------------------------


def _strip_code_fence(text: str) -> str:
    """剥离 Markdown 代码栅，返回内部文本；若无代码栅则原样返回"""
    match = _CODE_FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


def _extract_json_object(text: str) -> str:
    """从文本中提取第一个 {...} 块（应对 LLM 在 JSON 前后输出额外文本）"""
    match = _JSON_OBJECT_RE.search(text)
    if match:
        return match.group(0)
    return text


def parse_react_response(text: str) -> ReactParseResult:
    """
    解析 LLM 的 ReAct 输出文本为强类型结果对象。

    Args:
        text: LLM 原始输出字符串

    Returns:
        ToolCallResult 或 AnswerResult
    """
    original_text = text
    text = _strip_code_fence(text)
    text = _extract_json_object(text)

    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning(
            "parse_react_response: JSON 解析失败 (%s)，原始文本前100字符: %r，fallback 为 answer",
            exc,
            original_text[:100],
        )
        return AnswerResult(content=original_text, parse_failed=True)

    if not isinstance(data, dict):
        logger.warning(
            "parse_react_response: 解析结果非 dict，fallback 为 answer。text=%r",
            original_text[:100],
        )
        return AnswerResult(content=original_text, parse_failed=True)

    response_type = data.get("type", "")

    if response_type == "tool_call":
        name = data.get("name", "")
        arguments = data.get("arguments", {})
        if not name:
            logger.warning(
                "parse_react_response: type=tool_call 但 name 为空，fallback 为 answer"
            )
            return AnswerResult(content=original_text, parse_failed=True)
        if not isinstance(arguments, dict):
            logger.warning(
                "parse_react_response: arguments 非 dict（实为 %s），强制置空",
                type(arguments).__name__,
            )
            arguments = {}
        logger.debug(
            "parse_react_response: tool_call name='%s' arguments=%s", name, arguments
        )
        return ToolCallResult(name=name, arguments=arguments)

    if response_type == "answer":
        content = data.get("content", "")
        logger.debug(
            "parse_react_response: answer，content 前80字符=%r", content[:80]
        )
        return AnswerResult(content=str(content))

    # type 字段未知
    logger.warning(
        "parse_react_response: 未知 type='%s'，fallback 为 answer", response_type
    )
    return AnswerResult(content=original_text, parse_failed=True)
