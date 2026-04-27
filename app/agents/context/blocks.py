"""
ContextBlock 数据类定义

层次结构:
  ContextBlock (基类)
    ├── QuestionBlock    (QUESTION)
    ├── AnswerBlock      (ANSWER, 含 reference 列表)
    ├── FunctionBlock    (FUNCTION, role=user 为调用 / role=assistant 为返回)
    ├── ReturnBlock      (RETURN, 纯上下文标记，不参与 LLM 消息，call_block_id 指向对应 FunctionBlock)
    ├── ToolBlock        (TOOL, role=assistant, LLM 发起工具调用时写入)
    └── ToolReturnBlock  (TOOL_RETURN, role=user, 工具执行结果，*参与* LLM 消息)

序列化规则:
  - to_row()     -> dict  (可直接插入 context_blocks 表)
  - from_row(row) -> 具体子类实例  (经 BLOCK_REGISTRY 分发)
  - to_llm_message() -> {"role": str, "content": str}  (供 LLM API 使用)
  
  payload_json 存储子类专有字段:
    QuestionBlock    : {}  (无额外字段)
    AnswerBlock      : {"reference": [...]}
    FunctionBlock    : {"function_name": str, "arguments": {...}, "call_block_id": str|null}
    ReturnBlock      : {"call_block_id": str|null, "return_value": any|null}
    ToolBlock        : {"tool_name": str, "arguments": {...}, "tool_schema": dict|null, "call_block_id": str|null, "show_call_details": bool}
    ToolReturnBlock  : {"tool_name": str, "call_block_id": str|null, "result": any|null, "is_error": bool, "show_call_details": bool}

prompt_template 为类级常量 (ClassVar)，不参与序列化。
"""

import json
import logging
import uuid
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, List, Optional, Type

from app.agents.context.block_types import BlockType
from app.agents.context.errors import BlockDeserializationWarning, ContextSerializationError
from app.agents.context.roles import BlockRole

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Reference Chunk (RAG 检索结果)
# ---------------------------------------------------------------------------


@dataclass
class ReferenceChunk:
    """单条 RAG 引用"""

    id: int
    content: str
    source: str
    page: str
    score: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "source": self.source,
            "page": self.page,
            "score": self.score,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ReferenceChunk":
        return cls(
            id=int(d.get("id", 0)),
            content=str(d.get("content", "")),
            source=str(d.get("source", "")),
            page=str(d.get("page", "")),
            score=float(d.get("score", 0.0)),
        )


# ---------------------------------------------------------------------------
# 基类
# ---------------------------------------------------------------------------


@dataclass
class ContextBlock:
    """ContextBlock 基类"""

    prompt_template: ClassVar[str] = ""

    role: BlockRole
    content: str
    block_index: int
    block_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # 由子类覆写
    block_type: ClassVar[BlockType]

    def _payload(self) -> Dict[str, Any]:
        """子类专有字段，序列化到 payload_json。基类默认空字典。"""
        return {}

    def to_row(self) -> Dict[str, Any]:
        """序列化为可插入数据库的 dict"""
        try:
            return {
                "block_id": self.block_id,
                "block_index": self.block_index,
                "role": self.role.value if isinstance(self.role, BlockRole) else str(self.role),
                "block_type": self.block_type.value if isinstance(self.block_type, BlockType) else str(self.block_type),
                "content": self.content,
                "payload_json": json.dumps(self._payload(), ensure_ascii=False),
                "created_at": self.created_at,
            }
        except Exception as exc:
            raise ContextSerializationError(f"序列化 block {self.block_id} 失败: {exc}") from exc

    def to_dict(self) -> Dict[str, Any]:
        """序列化为可供 API 响应使用的完整 dict（含 payload 展开）"""
        base = self.to_row()
        base.pop("payload_json", None)
        base.update(self._payload())
        return base

    def to_llm_message(self) -> Dict[str, str]:
        """转换为 LLM API 消息格式"""
        role_val = self.role.value if isinstance(self.role, BlockRole) else str(self.role)
        return {"role": role_val, "content": self.content}

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "ContextBlock":
        """从数据库行反序列化。未知 block_type 回退为基类并发出警告。"""
        raw_type = row.get("block_type", "")
        registry = _get_registry()

        try:
            bt = BlockType(raw_type)
            target_cls = registry.get(bt, cls)
        except ValueError:
            warnings.warn(
                f"未知 block_type='{raw_type}'，回退为基类 ContextBlock",
                BlockDeserializationWarning,
                stacklevel=2,
            )
            logger.warning("未知 block_type='%s'，回退为基类", raw_type)
            target_cls = cls

        try:
            payload = json.loads(row.get("payload_json") or "{}")
        except (json.JSONDecodeError, TypeError) as exc:
            warnings.warn(
                f"block {row.get('block_id')} payload_json 解析失败: {exc}，payload 置空",
                BlockDeserializationWarning,
                stacklevel=2,
            )
            logger.warning("block %s payload_json 解析失败: %s", row.get("block_id"), exc)
            payload = {}

        try:
            role = BlockRole(row.get("role", "user"))
        except ValueError:
            logger.warning("未知 role='%s'，回退为 user", row.get("role"))
            role = BlockRole.USER

        return target_cls._from_row_impl(row, role, payload)

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "ContextBlock":
        """子类实现：从已解析的 row + payload 构建实例。基类实现仅还原基础字段。"""
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


# ---------------------------------------------------------------------------
# QuestionBlock
# ---------------------------------------------------------------------------


@dataclass
class QuestionBlock(ContextBlock):
    """用户提问 block"""

    block_type: ClassVar[BlockType] = BlockType.QUESTION
    prompt_template: ClassVar[str] = ""

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "QuestionBlock":
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


# ---------------------------------------------------------------------------
# AnswerBlock
# ---------------------------------------------------------------------------


@dataclass
class AnswerBlock(ContextBlock):
    """Agent 回答 block，包含 RAG reference 列表"""

    block_type: ClassVar[BlockType] = BlockType.ANSWER
    prompt_template: ClassVar[str] = ""

    reference: List[ReferenceChunk] = field(default_factory=list)

    def _payload(self) -> Dict[str, Any]:
        return {
            "reference": [r.to_dict() for r in self.reference],
        }

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        # 覆写：reference 已经是 list[dict] 格式
        base["reference"] = [r.to_dict() for r in self.reference]
        return base

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "AnswerBlock":
        raw_refs = payload.get("reference", [])
        refs: List[ReferenceChunk] = []
        for item in raw_refs:
            try:
                refs.append(ReferenceChunk.from_dict(item))
            except Exception as exc:
                logger.warning("ReferenceChunk 解析失败: %s，跳过", exc)
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            reference=refs,
        )


# ---------------------------------------------------------------------------
# FunctionBlock
# ---------------------------------------------------------------------------


@dataclass
class FunctionBlock(ContextBlock):
    """
    功能调用 block（调用与返回统一）
    - role=USER      → 用户主动触发的功能调用
    - role=ASSISTANT → LLM 对功能调用的返回结果
    call_block_id: 返回 block 指向对应调用 block 的 block_id，用于前端定位跳转
    """

    block_type: ClassVar[BlockType] = BlockType.FUNCTION
    prompt_template: ClassVar[str] = ""

    function_name: str = ""
    arguments: Dict[str, Any] = field(default_factory=dict)
    call_block_id: Optional[str] = None
    # 前端渲染颜色（CSS 合法颜色字符串，如 "#a78bfa" / "royalblue"），
    # 为 None 时前端采用默认样式。
    color: Optional[str] = None

    def _payload(self) -> Dict[str, Any]:
        return {
            "function_name": self.function_name,
            "arguments": self.arguments,
            "call_block_id": self.call_block_id,
            "color": self.color,
        }

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["function_name"] = self.function_name
        base["arguments"] = self.arguments
        base["call_block_id"] = self.call_block_id
        base["color"] = self.color
        return base

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "FunctionBlock":
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            function_name=str(payload.get("function_name", "")),
            arguments=dict(payload.get("arguments", {})),
            call_block_id=payload.get("call_block_id"),
            color=payload.get("color"),
        )


# ---------------------------------------------------------------------------
# ReturnBlock
# ---------------------------------------------------------------------------


@dataclass
class ReturnBlock(ContextBlock):
    """
    函数返回标记 block。
    - visible_to_llm=False（默认）时不参与 LLM 消息构建，仅作上下文窗口标记。
    - visible_to_llm=True 时以 role/content 参与 LLM messages（用于承载作答批改 prompt）。
    - call_block_id: 指向触发此返回的 FunctionBlock 的 block_id，为后续联动保留。
    - return_value: 可选的结构化返回值（如作答状态、stems_preview 等），供前端读取。
    - color: 可选渲染颜色，与对应 FunctionBlock 保持一致，便于前端统一视觉。
    """

    block_type: ClassVar[BlockType] = BlockType.RETURN
    prompt_template: ClassVar[str] = ""

    call_block_id: Optional[str] = None
    return_value: Optional[Any] = None
    visible_to_llm: bool = False
    color: Optional[str] = None

    def _payload(self) -> Dict[str, Any]:
        return {
            "call_block_id": self.call_block_id,
            "return_value": self.return_value,
            "visible_to_llm": self.visible_to_llm,
            "color": self.color,
        }

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["call_block_id"] = self.call_block_id
        base["return_value"] = self.return_value
        base["visible_to_llm"] = self.visible_to_llm
        base["color"] = self.color
        return base

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "ReturnBlock":
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            call_block_id=payload.get("call_block_id"),
            return_value=payload.get("return_value"),
            visible_to_llm=bool(payload.get("visible_to_llm", False)),
            color=payload.get("color"),
        )


# ---------------------------------------------------------------------------
# ToolBlock
# ---------------------------------------------------------------------------


@dataclass
class ToolBlock(ContextBlock):
    """
    LLM 决定调用工具时生成的 block（role=ASSISTANT）。
    payload: {tool_name, arguments, tool_schema, call_block_id}
    content: LLM 输出的原始 JSON 字符串（type=tool_call 部分）
    """

    block_type: ClassVar[BlockType] = BlockType.TOOL
    prompt_template: ClassVar[str] = ""

    tool_name: str = ""
    arguments: Dict[str, Any] = field(default_factory=dict)
    # 调用时的 OpenAI tool schema 快照（可选，便于调试）
    tool_schema: Optional[Dict[str, Any]] = None
    # 与之对应的 ToolReturnBlock.block_id（回填）
    call_block_id: Optional[str] = None
    # 与工具声明中的 show_call_details 一致；为 False 时前端不展示本工具块
    show_call_details: bool = True

    def _payload(self) -> Dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "tool_schema": self.tool_schema,
            "call_block_id": self.call_block_id,
            "show_call_details": self.show_call_details,
        }

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["tool_name"] = self.tool_name
        base["arguments"] = self.arguments
        base["tool_schema"] = self.tool_schema
        base["call_block_id"] = self.call_block_id
        base["show_call_details"] = self.show_call_details
        return base

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "ToolBlock":
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            tool_name=str(payload.get("tool_name", "")),
            arguments=dict(payload.get("arguments", {})),
            tool_schema=payload.get("tool_schema"),
            call_block_id=payload.get("call_block_id"),
            show_call_details=bool(payload.get("show_call_details", True)),
        )


# ---------------------------------------------------------------------------
# ToolReturnBlock
# ---------------------------------------------------------------------------


@dataclass
class ToolReturnBlock(ContextBlock):
    """
    工具执行完成后写入上下文的 block（role=USER）。
    与 ReturnBlock 的区别：ToolReturnBlock *参与* LLM messages，
    这样下一轮 LLM 能读到工具执行结果继续推理。
    payload: {tool_name, call_block_id, result, is_error}
    content: "[tool_result] " + JSON(result)
    """

    block_type: ClassVar[BlockType] = BlockType.TOOL_RETURN
    prompt_template: ClassVar[str] = ""

    tool_name: str = ""
    # 对应发起调用的 ToolBlock.block_id
    call_block_id: Optional[str] = None
    result: Any = None
    is_error: bool = False
    # 与对应 ToolBlock 一致，便于前端成对隐藏工具 UI
    show_call_details: bool = True

    def _payload(self) -> Dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "call_block_id": self.call_block_id,
            "result": self.result,
            "is_error": self.is_error,
            "show_call_details": self.show_call_details,
        }

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["tool_name"] = self.tool_name
        base["call_block_id"] = self.call_block_id
        base["result"] = self.result
        base["is_error"] = self.is_error
        base["show_call_details"] = self.show_call_details
        return base

    @classmethod
    def _from_row_impl(cls, row: Dict[str, Any], role: BlockRole, payload: Dict[str, Any]) -> "ToolReturnBlock":
        return cls(
            role=role,
            content=row.get("content", ""),
            block_index=int(row.get("block_index", 0)),
            block_id=row.get("block_id", str(uuid.uuid4())),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            tool_name=str(payload.get("tool_name", "")),
            call_block_id=payload.get("call_block_id"),
            result=payload.get("result"),
            is_error=bool(payload.get("is_error", False)),
            show_call_details=bool(payload.get("show_call_details", True)),
        )


# ---------------------------------------------------------------------------
# Block 注册表（延迟初始化避免循环引用）
# ---------------------------------------------------------------------------

_BLOCK_REGISTRY: Optional[Dict[BlockType, Type[ContextBlock]]] = None


def _get_registry() -> Dict[BlockType, Type[ContextBlock]]:
    global _BLOCK_REGISTRY
    if _BLOCK_REGISTRY is None:
        _BLOCK_REGISTRY = {
            BlockType.QUESTION: QuestionBlock,
            BlockType.ANSWER: AnswerBlock,
            BlockType.FUNCTION: FunctionBlock,
            BlockType.RETURN: ReturnBlock,
            BlockType.TOOL: ToolBlock,
            BlockType.TOOL_RETURN: ToolReturnBlock,
        }
    return _BLOCK_REGISTRY


# 公开名称，方便外部扩展
BLOCK_REGISTRY = _get_registry()
