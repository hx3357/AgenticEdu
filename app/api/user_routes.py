"""
用户管理接口（仅管理员可访问）
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import get_current_user, require_roles
from app.config import settings
from app.services.auth_service import auth_service

router = APIRouter(prefix="/users", tags=["用户管理"])


class UserCreateRequest(BaseModel):
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")
    role: str = Field(..., description="角色：admin/teacher/student")


class UserUpdateRequest(BaseModel):
    username: Optional[str] = Field(None, description="新用户名（不传则不修改）")
    password: Optional[str] = Field(None, description="新密码（不传则不修改）")
    role: Optional[str] = Field(None, description="新角色（不传则不修改）")


@router.get("", summary="分页查询用户列表")
async def list_users(
    page: int = 1,
    page_size: int = settings.user_page_size_default,
    search: Optional[str] = None,
    role: Optional[str] = None,
    _: dict = Depends(require_roles(["admin"])),
):
    page_size = min(page_size, settings.user_page_size_max)
    page = max(page, 1)
    offset = (page - 1) * page_size

    items, total = auth_service.list_users(
        search=search or None,
        role=role or None,
        offset=offset,
        limit=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", summary="创建用户")
async def create_user(
    body: UserCreateRequest,
    _: dict = Depends(require_roles(["admin"])),
):
    existed = auth_service.get_user_by_username(body.username)
    if existed:
        raise HTTPException(status_code=409, detail="用户名已存在")
    try:
        user = auth_service.create_user(body.username, body.password, body.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"user": user}


@router.put("/{user_id}", summary="更新用户信息")
async def update_user(
    user_id: int,
    body: UserUpdateRequest,
    current_user: dict = Depends(require_roles(["admin"])),
):
    target = auth_service.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 禁止当前管理员修改自己的角色，避免误降权
    if body.role is not None and user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="不能修改自己的角色")

    # 检查新用户名是否与他人冲突
    if body.username is not None and body.username != target["username"]:
        conflict = auth_service.get_user_by_username(body.username)
        if conflict:
            raise HTTPException(status_code=409, detail="用户名已被使用")

    try:
        updated = auth_service.update_user(
            user_id=user_id,
            username=body.username,
            password=body.password,
            role=body.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"user": updated}


@router.delete("/{user_id}", summary="删除用户")
async def delete_user(
    user_id: int,
    current_user: dict = Depends(require_roles(["admin"])),
):
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="不能删除当前登录的账号")

    target = auth_service.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    auth_service.delete_user(user_id)
    return {"message": f"用户 {target['username']} 已删除"}
