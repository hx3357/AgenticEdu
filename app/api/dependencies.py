"""
API 依赖项
"""

from typing import Dict, List

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.services.auth_service import auth_service

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme)) -> Dict:
    try:
        payload = auth_service.decode_access_token(token)
        user_id = int(payload.get("sub", "0"))
        user = auth_service.get_user_by_id(user_id)
        if not user:
            raise ValueError("用户不存在")
        return user
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"认证失败: {str(exc)}",
        ) from exc


def require_roles(roles: List[str]):
    def checker(current_user: Dict = Depends(get_current_user)) -> Dict:
        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足",
            )
        return current_user

    return checker
