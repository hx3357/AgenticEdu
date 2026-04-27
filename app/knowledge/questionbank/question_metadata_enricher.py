"""
题目元信息自动补全 pipeline

工作流程：
1. 从 AgentManager 拿到对应课程的源 ReinsAgent
2. 通过 MemoryCourseAgentFactory.create_from 克隆出一个独立内存 Agent，
   注入专用 system_prompt，RAG 行为与源 agent 保持一致
3. 并发（Semaphore 限流）对每道题调用 agent.ask，
   解析 LLM 返回的 JSON 三元组并回填到题目对象
4. 返回 EnrichReport（成功/跳过/失败统计）
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from app.config import settings
from app.schemas.question_bank import (
    QUESTION_TYPE_CHOICE,
    QUESTION_TYPE_SHORT_ANSWER,
    QuestionSetPayload,
)

if TYPE_CHECKING:
    from app.agents.agent_manager import AgentManager

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# 报告 DTO
# ──────────────────────────────────────────────────────────────

@dataclass
class EnrichReport:
    enriched_count: int = 0
    skipped_count: int = 0
    failed_questions: List[str] = field(default_factory=list)

    @property
    def warnings(self) -> List[str]:
        return self.failed_questions

    def as_dict(self) -> Dict[str, Any]:
        return {
            "enriched_count": self.enriched_count,
            "skipped_count": self.skipped_count,
            "failed_count": len(self.failed_questions),
            "failed_questions": self.failed_questions,
        }


# ──────────────────────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────────────────────

def _format_type_detail(question: Dict[str, Any]) -> str:
    """将类型专有字段格式化为可读文本，附在 user message 里供 LLM 参考"""
    q_type = question.get("type", "")
    if q_type == QUESTION_TYPE_CHOICE:
        options = question.get("options", [])
        options_text = "\n".join(
            f"  {o.get('id', '')}: {o.get('text', '')}" for o in options
        )
        correct_ids = question.get("correct_option_ids", [])
        return f"选项：\n{options_text}\n正确答案：{', '.join(correct_ids)}"
    if q_type == QUESTION_TYPE_SHORT_ANSWER:
        return f"参考答案：{question.get('correct_answer', '')}"
    return ""


def _parse_triple(text: str) -> Optional[Dict[str, str]]:
    """
    从 LLM 响应文本中提取第一个完整 JSON 对象，
    校验三元组字段是否合法并返回，不合法字段回退为空字符串。
    """
    # 提取第一个 {...} 块
    match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group())
    except json.JSONDecodeError:
        return None

    valid_dims = set(settings.cognitive_dimensions)
    valid_diffs = set(settings.difficulty_levels)

    summary = str(data.get("exam_point_summary", "")).strip()
    dim = str(data.get("cognitive_dimension", "")).strip()
    diff = str(data.get("difficulty", "")).strip()

    return {
        "exam_point_summary": summary,
        "cognitive_dimension": dim if dim in valid_dims else "",
        "difficulty": diff if diff in valid_diffs else "",
    }


def _needs_enrich(question: Dict[str, Any], overwrite: bool) -> bool:
    """判断是否需要对该题执行补全（三元组任意一个为空，或 overwrite=True）"""
    if overwrite:
        return True
    return not (
        question.get("exam_point_summary", "").strip()
        and question.get("cognitive_dimension", "").strip()
        and question.get("difficulty", "").strip()
    )


# ──────────────────────────────────────────────────────────────
# 主类
# ──────────────────────────────────────────────────────────────

class QuestionMetadataEnricher:
    """批量为题目生成 (exam_point_summary, cognitive_dimension, difficulty) 三元组"""

    def __init__(self, agent_manager: "AgentManager") -> None:
        self._manager = agent_manager

    async def enrich_bank(
        self,
        course_code: str,
        sets: List[QuestionSetPayload],
    ) -> EnrichReport:
        """
        就地修改 sets 内题目的三元组字段。
        返回 EnrichReport（成功/跳过/失败统计）。
        """
        report = EnrichReport()

        if not settings.question_enricher_enabled:
            logger.info("QuestionMetadataEnricher: 已禁用（question_enricher_enabled=False），跳过")
            for s in sets:
                report.skipped_count += len(s.questions)
            return report

        # 获取源 agent
        source_agent = await self._manager.get_agent(course_code)
        if source_agent is None:
            msg = f"课程 {course_code} 的 agent 不存在，跳过元信息补全"
            logger.warning("QuestionMetadataEnricher: %s", msg)
            for s in sets:
                report.skipped_count += len(s.questions)
            report.failed_questions.append(msg)
            return report

        # 克隆内存 agent（独立上下文，专用 system_prompt）
        factory = self._manager.memory_agent_factory
        memory_agent = await factory.create_from(
            source=source_agent,
            name=settings.question_enricher_agent_name,
            system_prompt=settings.question_enricher_system_prompt,
        )
        session_id = factory.default_session_id

        # 并发控制
        semaphore = asyncio.Semaphore(settings.question_enricher_max_concurrency)

        async def _enrich_one(question: Dict[str, Any], set_index: int, q_index: int) -> None:
            q_id = question.get("id", f"set{set_index}_q{q_index}")
            stem = question.get("stem", "")
            stem_preview = stem[: settings.question_enricher_log_stem_max]

            if not _needs_enrich(question, settings.question_enricher_overwrite_existing):
                logger.debug(
                    "QuestionMetadataEnricher: 跳过已完整题目 id=%s stem=%.60s",
                    q_id, stem_preview,
                )
                report.skipped_count += 1
                return

            type_detail = _format_type_detail(question)
            user_message = settings.question_enricher_user_prompt_template.format(
                type=question.get("type", ""),
                stem=stem,
                type_detail=type_detail,
            )

            async with semaphore:
                try:
                    # 每题前清空 context，保证题间独立
                    memory_agent.context_manager.clear(session_id)

                    answer_block = await asyncio.wait_for(
                        memory_agent.ask(session_id=session_id, question=user_message),
                        timeout=settings.question_enricher_timeout_seconds,
                    )
                    raw_response = answer_block.content

                    logger.debug(
                        "QuestionMetadataEnricher [id=%s] LLM 原始响应: %s",
                        q_id, raw_response,
                    )

                    triple = _parse_triple(raw_response)
                    if triple is None:
                        raise ValueError(f"无法从响应中解析 JSON 三元组: {raw_response[:200]!r}")

                    # 按 overwrite 策略回填
                    overwrite = settings.question_enricher_overwrite_existing
                    filled: Dict[str, str] = {}
                    for key in ("exam_point_summary", "cognitive_dimension", "difficulty"):
                        new_val = triple.get(key, "")
                        if overwrite or not question.get(key, "").strip():
                            question[key] = new_val
                            filled[key] = new_val

                    logger.info(
                        "QuestionMetadataEnricher [id=%s type=%s] 归纳完成\n"
                        "  题干: %s\n"
                        "  归纳结果: summary=%r dim=%r diff=%r\n"
                        "  最终回填: %s",
                        q_id,
                        question.get("type", ""),
                        stem_preview + ("..." if len(stem) > settings.question_enricher_log_stem_max else ""),
                        triple.get("exam_point_summary", ""),
                        triple.get("cognitive_dimension", ""),
                        triple.get("difficulty", ""),
                        {k: question.get(k, "") for k in ("exam_point_summary", "cognitive_dimension", "difficulty")},
                    )
                    report.enriched_count += 1

                except Exception as exc:
                    warn_msg = f"题目 id={q_id} 元信息补全失败: {exc}"
                    logger.warning(
                        "QuestionMetadataEnricher: %s\n  题干: %s",
                        warn_msg, stem_preview,
                    )
                    report.failed_questions.append(warn_msg)

        # 收集所有题目的协程任务
        tasks = []
        for set_idx, q_set in enumerate(sets):
            for q_idx, question in enumerate(q_set.questions):
                tasks.append(_enrich_one(question, set_idx, q_idx))

        if tasks:
            await asyncio.gather(*tasks)

        logger.info(
            "QuestionMetadataEnricher: 补全完成 enriched=%d skipped=%d failed=%d",
            report.enriched_count, report.skipped_count, len(report.failed_questions),
        )
        return report
