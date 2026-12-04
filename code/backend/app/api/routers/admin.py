from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import require_admin
from app.core.config import settings
from app.repositories import config_repository, run_repository, user_repository
from app.services import auto_trigger, ingest_service, mlflow_service, model_refresh, retrain_service

router = APIRouter(prefix="/admin")

ROLES = {"admin", "doctor", "nurse"}


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str = "doctor"


class PasswordRequest(BaseModel):
    password: str


class RegisterCheckpointRequest(BaseModel):
    model_path: str | None = None
    model_key: str | None = None
    version_tag: str = Field(
        default="dermalitenet",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9._-]+$",
    )


@router.post("/seed-models", dependencies=[Depends(require_admin)])
def seed_models():
    try:
        with ingest_service.workspace_lease() as locked:
            if not locked:
                raise HTTPException(status_code=409, detail="Đang có lượt sử dụng dữ liệu")
            return {"created": mlflow_service.seed_models()}
    except (ValueError, FileNotFoundError) as err:
        raise HTTPException(status_code=409, detail=str(err)) from err


@router.get("/models", dependencies=[Depends(require_admin)])
def list_models():
    return {"model_name": settings.MLFLOW_MODEL_NAME, "versions": mlflow_service.list_versions()}


@router.post("/register-checkpoint", dependencies=[Depends(require_admin)])
def register_checkpoint(payload: RegisterCheckpointRequest):
    try:
        return mlflow_service.register_checkpoint(
            model_path=payload.model_path,
            model_key=payload.model_key,
            version_tag=payload.version_tag.strip() or "dermalitenet",
        )
    except (FileNotFoundError, ValueError, RuntimeError, KeyError) as err:
        raise HTTPException(status_code=400, detail=f"Không đăng ký được checkpoint: {err}")


@router.get("/config", dependencies=[Depends(require_admin)])
def get_config():
    return config_repository.get_config()


@router.put("/config", dependencies=[Depends(require_admin)])
def update_config(value: dict = Body(...), admin=Depends(require_admin)):
    try:
        config_repository.validate_retrain_config(value)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    return config_repository.set_config(value, updated_by=admin["username"])


@router.post("/ingest-reviews", dependencies=[Depends(require_admin)])
def ingest_reviews():
    try:
        return ingest_service.ingest_reviews()
    except (OSError, ValueError) as err:
        raise HTTPException(status_code=409, detail=str(err)) from err


@router.post("/retrain", dependencies=[Depends(require_admin)])
def retrain():
    try:
        return retrain_service.trigger("manual")
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err


@router.post("/promote/{version}")
def promote(request: Request, version: int, admin=Depends(require_admin)):
    result = retrain_service.publish_registered(version, actor=admin["username"])
    if result["status"] == "busy":
        raise HTTPException(status_code=409, detail="Đang có lượt ingest, retrain hoặc phát hành khác")
    if not result.get("promoted"):
        raise HTTPException(status_code=409, detail=result.get("error") or "Chỉ có thể Promote phiên bản ở Staging")
    try:
        model_refresh.reload_if_changed(request.app, force=True)
    except Exception:
        return {"status": "pending_reload", "promoted_version": version}
    return {"status": "ok", "promoted_version": version,
            "serving_model": request.app.state.model_service.model_version}


@router.post("/eval-production-val", dependencies=[Depends(require_admin)])
def eval_production_val():
    from app.services import trainer
    from app.services.checkpoint_service import normalize_checkpoint

    production = mlflow_service.get_production()
    if production is None:
        raise HTTPException(status_code=404, detail="Chưa có model Production")
    try:
        checkpoint = mlflow_service.load_version_checkpoint(production["version"])
        identity = normalize_checkpoint(checkpoint)
        metrics = trainer.evaluate_checkpoint_on_val(checkpoint)
        if not metrics:
            raise ValueError("Tập validation chưa sẵn sàng")
        mlflow_service.update_run_metrics(production["version"], metrics)
    except Exception as err:
        raise HTTPException(status_code=409, detail=f"Không đánh giá được Production: {err}") from err
    return {"version": production["version"], "tag": production["tag"],
            "model_version": f"{identity['model_name']}_{identity['version']}", "val_metrics": metrics}


@router.get("/gate", dependencies=[Depends(require_admin)])
def gate_preview(version: Annotated[int | None, Query(ge=1)] = None):
    versions = mlflow_service.list_versions()
    production = mlflow_service.get_production(versions)
    if version is None:
        candidate = mlflow_service.get_candidate(versions)
    else:
        candidate = next((item for item in versions if item["version"] == version), None)
        if candidate is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên bản mô hình")
    if production is None or candidate is None:
        return {"production": production, "candidate": candidate, "gate": None}
    config = config_repository.get_config()
    try:
        gate = mlflow_service.evaluate_gate(production["metrics"], candidate["metrics"], config.get("promote_rules"))
    except (KeyError, TypeError, ValueError):
        gate = None
    return {"production": production, "candidate": candidate, "gate": gate}


@router.get("/trigger-status", dependencies=[Depends(require_admin)])
def trigger_status():
    return auto_trigger.status()


@router.get("/runs", dependencies=[Depends(require_admin)])
def list_runs():
    rows = run_repository.list_runs()
    return {"runs": [dict(row) for row in rows]}


@router.get("/users", dependencies=[Depends(require_admin)])
def list_users():
    return {"users": user_repository.list_users()}


@router.post("/users", status_code=201)
def create_user(payload: CreateUserRequest, _admin=Depends(require_admin)):
    username = payload.username.strip()
    if not username or not payload.password:
        raise HTTPException(status_code=400, detail="Thiếu tài khoản hoặc mật khẩu")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu tối thiểu 6 ký tự")
    if payload.role not in ROLES:
        raise HTTPException(status_code=400, detail=f"Role không hợp lệ (cho phép: {', '.join(sorted(ROLES))})")
    if not user_repository.create_user(username, payload.password, payload.role):
        raise HTTPException(status_code=409, detail="Tài khoản đã tồn tại")
    return {"username": username, "role": payload.role}


@router.put("/users/{username}/password")
def reset_password(username: str, payload: PasswordRequest, _admin=Depends(require_admin)):
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu tối thiểu 6 ký tự")
    if not user_repository.set_password(username, payload.password):
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    return {"status": "ok", "username": username}


@router.delete("/users/{username}")
def delete_user(username: str, admin=Depends(require_admin)):
    if username == admin["username"]:
        raise HTTPException(status_code=400, detail="Không thể tự xoá tài khoản đang đăng nhập")
    result = user_repository.delete_user(username)
    if result == "missing":
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    if result == "last_admin":
        raise HTTPException(status_code=400, detail="Không thể xoá admin cuối cùng")
    return {"status": "ok", "deleted": username}


@router.post("/reload-model", dependencies=[Depends(require_admin)])
def reload_model(
    request: Request,
    model_path: str = Body(default=None, embed=True),
    model_key: str = Body(default=None, embed=True),
):
    if model_path or model_key:
        raise HTTPException(status_code=400, detail="Đăng ký và kiểm tra checkpoint qua Model Registry trước khi phát hành.")
    try:
        model_refresh.reload_if_changed(request.app, force=True)
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"Không nạp được Production: {err}") from err
    return {"status": "ok", "model_version": request.app.state.model_service.model_version}
