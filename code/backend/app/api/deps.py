from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services import auth_service

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
):
    """Xác thực JWT Bearer và khai báo security scheme cho Swagger UI."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    try:
        payload = auth_service.decode_token(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập hết hạn hoặc không hợp lệ")
    return {"username": payload.get("sub"), "role": payload.get("role")}


def require_admin(user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Cần quyền admin")
    return user
