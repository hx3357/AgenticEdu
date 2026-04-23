"""
认证相关接口
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import get_current_user, require_roles
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["认证"])


class LoginRequest(BaseModel):
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")


class RegisterRequest(BaseModel):
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")
    role: str = Field(..., description="角色：admin/teacher/student")


@router.post("/login", summary="用户登录")
async def login(body: LoginRequest):
    user = auth_service.authenticate_user(username=body.username, password=body.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    access_token = auth_service.create_access_token(user=user)
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.post("/register", summary="创建用户（管理员）")
async def register(
    body: RegisterRequest,
    _: dict = Depends(require_roles(["admin"])),
):
    existed = auth_service.get_user_by_username(body.username)
    if existed:
        raise HTTPException(status_code=409, detail="用户名已存在")
    user = auth_service.create_user(body.username, body.password, body.role)
    return {"user": user}


@router.get("/me", summary="获取当前用户")
async def me(current_user: dict = Depends(get_current_user)):
    return {"user": current_user}


@router.post("/logout", summary="用户登出")
async def logout(current_user: Optional[dict] = Depends(get_current_user)):
    return {"message": f"用户 {current_user['username']} 已登出"}
