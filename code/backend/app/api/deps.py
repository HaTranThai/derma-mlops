from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.repositories import user_repository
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
    user_id = payload.get("uid")
    version = payload.get("rev")
    if type(user_id) is not int or user_id < 1 or type(version) is not int:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập lại")
    user = user_repository.get_session_user(user_id)
    if (user is None or user["username"] != payload.get("sub")
            or user["auth_version"] != version or user["role"] not in {"admin", "doctor", "nurse"}):
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không còn hiệu lực")
    return {"id": user["id"], "username": user["username"], "role": user["role"]}


def require_admin(user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Cần quyền admin")
    return user


def require_doctor(user=Depends(get_current_user)):
    if user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Chỉ bác sĩ được xác nhận nhãn")
    return user
