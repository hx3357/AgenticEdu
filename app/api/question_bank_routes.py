"""
题库 API 路由

端点：
  GET    /courses/{course_id}/question-bank        — 获取完整题库（任意登录用户）
  PUT    /courses/{course_id}/question-bank        — 全量保存题库（teacher/admin）
  DELETE /courses/{course_id}/question-bank        — 删除题库（teacher/admin）
  GET    /courses/{course_id}/question-bank/meta   — 获取题库摘要（任意登录用户）

权限逻辑与 routes.py 保持一致，复用 _ensure_can_modify_course。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import get_current_user, require_roles
from app.schemas.question_bank import QuestionBankPayload
from app.services.course_service import course_service
from app.knowledge.questionbank.question_bank_service import question_bank_service

router = APIRouter(tags=["题库管理"])


def _get_course_or_404(course_id: str):
    course = course_service.get_course_by_code(course_id)
    if not course:
        raise HTTPException(status_code=404, detail=f"课程 {course_id} 不存在")
    return course


def _ensure_can_modify_course(course: dict, user: dict) -> None:
    """复用 routes.py 的权限逻辑：admin 不受限，teacher 只能改自己课程"""
    if user["role"] == "admin":
        return
    if user["role"] == "teacher" and course.get("teacher_id") == user["id"]:
        return
    raise HTTPException(status_code=403, detail="无权操作该课程的题库")


# ──────────────────────────────────────────────────────────────
# GET meta
# ──────────────────────────────────────────────────────────────

@router.get(
    "/courses/{course_id}/question-bank/meta",
    summary="获取题库摘要",
)
async def get_question_bank_meta(
    course_id: str,
    _: dict = Depends(get_current_user),
):
    """返回题库是否存在及统计信息（不含题目内容）"""
    course = _get_course_or_404(course_id)
    meta = question_bank_service.get_meta(course["id"])
    if meta is None:
        return {
            "has_bank": False,
            "set_count": 0,
            "question_count": 0,
            "incomplete_count": 0,
        }
    return meta


# ──────────────────────────────────────────────────────────────
# GET full bank
# ──────────────────────────────────────────────────────────────

@router.get(
    "/courses/{course_id}/question-bank",
    summary="获取完整题库",
)
async def get_question_bank(
    request: Request,
    course_id: str,
    _: dict = Depends(get_current_user),
):
    """返回题库全量数据（题单 + 题目），不存在返回 404"""
    course = _get_course_or_404(course_id)
    agent_manager = request.app.state.agent_manager
    bank = await question_bank_service.get_bank(
        vector_store=agent_manager.vector_store,
        course_id=course["id"],
        course_code=course_id,
    )
    if bank is None:
        raise HTTPException(status_code=404, detail="该课程尚未建立题库")
    return {"bank": bank}


# ──────────────────────────────────────────────────────────────
# PUT（全量 upsert）
# ──────────────────────────────────────────────────────────────

@router.put(
    "/courses/{course_id}/question-bank",
    summary="保存题库（全量 upsert）",
)
async def upsert_question_bank(
    request: Request,
    course_id: str,
    body: QuestionBankPayload,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    """
    全量覆盖保存题库。
    - 自动补全考点概述 / 认知维度 / 难度三元组（LLM 归纳）
    - embed 考点概述并存入 Chroma
    - 返回保存结果 + 归纳报告（enriched/skipped/failed 计数）
    """
    course = _get_course_or_404(course_id)
    _ensure_can_modify_course(course, current_user)

    agent_manager = request.app.state.agent_manager
    try:
        result = await question_bank_service.upsert_bank(
            agent_manager=agent_manager,
            course_id=course["id"],
            course_code=course_id,
            payload=body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"保存题库时发生错误: {exc}") from exc

    return {
        "message": "题库保存成功",
        "bank": result["bank"],
        "enrich_report": result["enrich_report"],
    }


# ──────────────────────────────────────────────────────────────
# DELETE
# ──────────────────────────────────────────────────────────────

@router.delete(
    "/courses/{course_id}/question-bank",
    summary="删除题库",
)
async def delete_question_bank(
    request: Request,
    course_id: str,
    current_user: dict = Depends(require_roles(["teacher", "admin"])),
):
    course = _get_course_or_404(course_id)
    _ensure_can_modify_course(course, current_user)

    agent_manager = request.app.state.agent_manager
    deleted = await question_bank_service.delete_bank(
        vector_store=agent_manager.vector_store,
        course_id=course["id"],
        course_code=course_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="该课程尚未建立题库")
    return {"message": "题库已删除"}
