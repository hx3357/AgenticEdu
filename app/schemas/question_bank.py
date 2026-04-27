"""
题库数据模型（Pydantic v2）

设计要点
- 题目类型通过 discriminator="type" 做可辨识联合，新增类型仅需：
    1. 新建子类
    2. 在 QUESTION_MODEL_REGISTRY 登记
    3. 在 settings.supported_question_types 登记
- cognitive_dimension / difficulty 均为枚举（允许空字符串），枚举值来自
  settings.cognitive_dimensions / settings.difficulty_levels，运行时动态生成。
- to_chroma_doc / from_chroma_doc 提供与 Chroma metadata dict 之间的双向转换。
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.config import settings

# ──────────────────────────────────────────────────────────────
# 辅助：动态合法值集合（来自配置，避免硬编码）
# ──────────────────────────────────────────────────────────────

def _valid_cognitive_dimensions() -> set:
    return set(settings.cognitive_dimensions) | {""}


def _valid_difficulty_levels() -> set:
    return set(settings.difficulty_levels) | {""}


# ──────────────────────────────────────────────────────────────
# 题型常量
# ──────────────────────────────────────────────────────────────

QUESTION_TYPE_CHOICE = "choice"
QUESTION_TYPE_SHORT_ANSWER = "short_answer"


# ──────────────────────────────────────────────────────────────
# 基础模型
# ──────────────────────────────────────────────────────────────

class OptionItem(BaseModel):
    """选择题单个选项"""
    id: str = Field(..., description="选项标识，如 A / B / C")
    text: str = Field(..., description="选项文本")


class BaseQuestion(BaseModel):
    """所有题型的公共字段"""
    id: str = Field(default_factory=lambda: f"q_{uuid.uuid4().hex[:8]}", description="题目稳定 id")
    type: str = Field(..., description="题目类型，作为 discriminator")
    stem: str = Field(..., max_length=settings.question_stem_max_length, description="题干")
    analysis: Optional[str] = Field(default=None, description="题目解析（可空）")
    # 元信息三元组（由自动补全 pipeline 填充，也可手动填写）
    exam_point_summary: str = Field(default="", description="考点概述，用于向量 embedding")
    cognitive_dimension: str = Field(default="", description="认知维度枚举值")
    difficulty: str = Field(default="", description="难度枚举值")

    @model_validator(mode="after")
    def _validate_enums(self) -> "BaseQuestion":
        if self.cognitive_dimension not in _valid_cognitive_dimensions():
            raise ValueError(
                f"cognitive_dimension 必须是 {sorted(settings.cognitive_dimensions)} 或空字符串，"
                f"实际收到: {self.cognitive_dimension!r}"
            )
        if self.difficulty not in _valid_difficulty_levels():
            raise ValueError(
                f"difficulty 必须是 {sorted(settings.difficulty_levels)} 或空字符串，"
                f"实际收到: {self.difficulty!r}"
            )
        return self


# ──────────────────────────────────────────────────────────────
# 具体题型
# ──────────────────────────────────────────────────────────────

class ChoiceQuestion(BaseQuestion):
    """选择题（单选 / 多选均支持）"""
    type: str = Field(default=QUESTION_TYPE_CHOICE, frozen=True)
    options: List[OptionItem] = Field(..., description="选项列表")
    correct_option_ids: List[str] = Field(..., description="正确选项 id 列表")

    @model_validator(mode="after")
    def _validate_options(self) -> "ChoiceQuestion":
        if len(self.options) > settings.question_option_max_count:
            raise ValueError(
                f"选项数量不能超过 {settings.question_option_max_count}，实际: {len(self.options)}"
            )
        option_ids = {o.id for o in self.options}
        for cid in self.correct_option_ids:
            if cid not in option_ids:
                raise ValueError(f"correct_option_ids 中的 {cid!r} 不在选项列表内")
        return self


class ShortAnswerQuestion(BaseQuestion):
    """简答题"""
    type: str = Field(default=QUESTION_TYPE_SHORT_ANSWER, frozen=True)
    correct_answer: str = Field(..., description="参考答案文本")


# ──────────────────────────────────────────────────────────────
# 可辨识联合（discriminated union）
# ──────────────────────────────────────────────────────────────

# 使用 Annotated + Field(discriminator=...) 需 Python 3.9+，此处用简化写法
QuestionUnion = ChoiceQuestion | ShortAnswerQuestion


# ──────────────────────────────────────────────────────────────
# 类型注册表（数据驱动：新增类型仅需在此登记）
# ──────────────────────────────────────────────────────────────

QUESTION_MODEL_REGISTRY: Dict[str, type] = {
    QUESTION_TYPE_CHOICE: ChoiceQuestion,
    QUESTION_TYPE_SHORT_ANSWER: ShortAnswerQuestion,
}


def parse_question(data: Dict[str, Any]) -> BaseQuestion:
    """从原始 dict 按 type 字段路由到对应模型并校验"""
    q_type = data.get("type", "")
    model_cls = QUESTION_MODEL_REGISTRY.get(q_type)
    if model_cls is None:
        raise ValueError(
            f"不支持的题目类型: {q_type!r}，支持: {list(QUESTION_MODEL_REGISTRY)}"
        )
    return model_cls.model_validate(data)


# ──────────────────────────────────────────────────────────────
# 题单 / 题库 DTO
# ──────────────────────────────────────────────────────────────

class QuestionSetPayload(BaseModel):
    """题单（含题目列表）"""
    title: str = Field(..., description="题单标题")
    description: str = Field(default="", description="题单描述（可空）")
    questions: List[Dict[str, Any]] = Field(default_factory=list, description="题目列表（原始 dict，由 parse_question 校验）")

    @model_validator(mode="after")
    def _validate_questions(self) -> "QuestionSetPayload":
        if len(self.questions) > settings.question_set_max_questions:
            raise ValueError(
                f"单题单题目数不能超过 {settings.question_set_max_questions}"
            )
        # 逐题校验（校验失败抛 ValueError，由路由层转 400）
        parsed = []
        for i, q_data in enumerate(self.questions):
            try:
                parsed.append(parse_question(q_data))
            except Exception as e:
                raise ValueError(f"题单「{self.title}」第 {i + 1} 题校验失败: {e}") from e
        # 将 parsed 模型回写为 dict（保留 default 字段）
        self.questions = [q.model_dump() for q in parsed]
        return self


class QuestionBankPayload(BaseModel):
    """整个题库的 PUT 请求体"""
    sets: List[QuestionSetPayload] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_sets(self) -> "QuestionBankPayload":
        if len(self.sets) > settings.question_bank_max_sets:
            raise ValueError(
                f"题单数量不能超过 {settings.question_bank_max_sets}"
            )
        return self


# ──────────────────────────────────────────────────────────────
# Chroma 文档转换辅助
# ──────────────────────────────────────────────────────────────

def _is_question_incomplete(q: Dict[str, Any]) -> bool:
    """三元组任意一个为空 → 未完成"""
    return not (
        q.get("exam_point_summary", "").strip()
        and q.get("cognitive_dimension", "").strip()
        and q.get("difficulty", "").strip()
    )


def to_chroma_doc(
    question: Dict[str, Any],
    set_index: int,
    question_index: int,
    set_title: str = "",
) -> Dict[str, Any]:
    """
    将一道题转换为 Chroma add_documents 期望的格式：
      { "content": <embedding 文本>, "metadata": { ... 所有展平字段 ... } }

    Chroma metadata 只支持 str / int / float / bool，嵌套结构序列化为 JSON string。
    """
    exam_point = question.get("exam_point_summary", "").strip()
    embed_text = exam_point if exam_point else settings.question_empty_summary_placeholder
    incomplete = _is_question_incomplete(question)

    # 类型专有字段序列化为 payload_json
    q_type = question.get("type", "")
    payload: Dict[str, Any] = {}
    if q_type == QUESTION_TYPE_CHOICE:
        payload = {
            "options": question.get("options", []),
            "correct_option_ids": question.get("correct_option_ids", []),
        }
    elif q_type == QUESTION_TYPE_SHORT_ANSWER:
        payload = {"correct_answer": question.get("correct_answer", "")}

    metadata: Dict[str, Any] = {
        "question_id": question.get("id", f"q_{uuid.uuid4().hex[:8]}"),
        "set_index": set_index,
        "set_title": set_title,
        "question_index": question_index,
        "type": q_type,
        "stem": question.get("stem", ""),
        "payload_json": json.dumps(payload, ensure_ascii=False),
        "analysis": question.get("analysis") or "",
        "exam_point_summary": question.get("exam_point_summary", ""),
        "cognitive_dimension": question.get("cognitive_dimension", ""),
        "difficulty": question.get("difficulty", ""),
        "is_incomplete": incomplete,
    }
    return {"content": embed_text, "metadata": metadata}


def from_chroma_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    将 Chroma 检索结果（包含 content 和 metadata）还原为题目 dict。
    payload_json 会被展开回对应字段。
    """
    meta = doc.get("metadata", {})
    q_type = meta.get("type", "")
    payload: Dict[str, Any] = {}
    try:
        payload = json.loads(meta.get("payload_json", "{}"))
    except (json.JSONDecodeError, TypeError):
        pass

    question: Dict[str, Any] = {
        "id": meta.get("question_id", ""),
        "type": q_type,
        "stem": meta.get("stem", ""),
        "analysis": meta.get("analysis") or None,
        "exam_point_summary": meta.get("exam_point_summary", ""),
        "cognitive_dimension": meta.get("cognitive_dimension", ""),
        "difficulty": meta.get("difficulty", ""),
        "is_incomplete": meta.get("is_incomplete", True),
    }
    question.update(payload)
    return question
