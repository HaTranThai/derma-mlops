import io
import logging
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool
from app.api.deps import get_current_user, require_doctor
from app.api.schemas import PredictResponse
from app.core.config import settings
from app.repositories import case_repository
from app.services.checkpoint_service import DERMALITENET_CLASSES

router = APIRouter(prefix="/cases", tags=["cases"])
logger = logging.getLogger("cases")
CaseFilter = Literal["all", "draft", "submitted", "in_review", "needs_info", "completed"]
ImageType = Literal["locator", "closeup", "dermoscopic"]
CaseRevision = Annotated[datetime | None, Header(alias="X-Case-Revision")]
FakePatientCode = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^BN-DEMO-[A-Za-z0-9]{1,20}$")]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
_IMAGE_FORMATS = {"JPEG": ("jpeg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}


class CreateCase(BaseModel):
    patient_code: FakePatientCode
    lesion_location: RequiredText = Field(max_length=100)
    referral_reason: RequiredText = Field(max_length=500)


class SubmitCase(BaseModel):
    note: str = Field("", max_length=500)


class RequestSupplement(BaseModel):
    note: RequiredText = Field(max_length=500)


class CompleteCase(BaseModel):
    assessment: Literal["label", "inconclusive", "out_of_scope"]
    label: str | None = None
    note: RequiredText = Field(max_length=1000)
    next_action: Literal["follow_up", "in_person", "return_to_referrer"]


def case_user(user=Depends(get_current_user)):
    if user["role"] not in ("doctor", "nurse"):
        raise HTTPException(status_code=403, detail="Hồ sơ dành cho bác sĩ và điều dưỡng")
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="Đăng nhập lại để làm việc với hồ sơ")
    return user


def _case(case_id, user):
    owner = user["id"] if user["role"] == "nurse" else None
    case = case_repository.get_case(case_id, owner)
    if case is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ")
    return case


def _editable(case, user):
    if case["submitted_by"] != user["id"]:
        raise HTTPException(status_code=403, detail="Chỉ người tiếp nhận được bổ sung hồ sơ")
    if case["status"] not in ("draft", "needs_info"):
        raise HTTPException(status_code=409, detail="Hồ sơ đang ở trạng thái không thể bổ sung")


def _image(case_id, image_id):
    item = case_repository.get_image(case_id, image_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh trong hồ sơ")
    return item


def _storage(request):
    storage = request.app.state.storage
    if storage is None:
        raise HTTPException(status_code=503, detail="Kho ảnh chưa sẵn sàng")
    return storage


def _read_image(request, item):
    storage = _storage(request)
    try:
        data, _ = storage.get_object(item["object_key"])
    except Exception as err:
        raise HTTPException(status_code=503, detail="Chưa đọc được ảnh. Vui lòng thử lại.") from err
    return data


def _image_view(case_id, image):
    return {**image, "url": f"/api/cases/{case_id}/images/{image['id']}/file"}


def _check_revision(case, revision):
    if revision is not None and revision != case["updated_at"]:
        raise HTTPException(status_code=409, detail="Hồ sơ đã thay đổi. Hãy xem lại trước khi xác nhận.")


def _transition(case, target, user, revision, **data):
    _check_revision(case, revision)
    updated = case_repository.transition(case["id"], case["status"], target, user,
                                          expected_updated_at=case["updated_at"], **data)
    if updated is None:
        raise HTTPException(status_code=409, detail="Hồ sơ vừa thay đổi hoặc chưa có ảnh hay nội dung bổ sung cần thiết.")
    return updated


@router.get("")
def list_cases(
    status: CaseFilter = "all",
    q: str = Query("", max_length=40),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    user=Depends(case_user),
):
    owner = user["id"] if user["role"] == "nurse" else None
    items, total = case_repository.list_cases(owner, status, q.strip().upper(), limit, (page - 1) * limit)
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.post("", status_code=201)
def create_case(payload: CreateCase, user=Depends(case_user)):
    if user["role"] != "nurse":
        raise HTTPException(status_code=403, detail="Điều dưỡng tiếp nhận hồ sơ mới")
    return case_repository.create_case(payload.patient_code, payload.lesion_location, payload.referral_reason, user)


@router.get("/{case_id}")
def detail(case_id: UUID, user=Depends(case_user)):
    case = _case(case_id, user)
    images, events = case_repository.case_content(case_id)
    if user["role"] == "nurse":
        images = [{key: image[key] for key in ("id", "image_type", "created_at")} for image in images]
    return {**case, "can_edit": case["submitted_by"] == user["id"] and case["status"] in ("draft", "needs_info"),
            "images": [_image_view(case_id, image) for image in images], "events": events}


@router.post("/{case_id}/images", status_code=201)
def add_image(request: Request, case_id: UUID, image_type: ImageType = Form(...),
              file: UploadFile = File(...), user=Depends(case_user), revision: CaseRevision = None):
    case = _case(case_id, user)
    _editable(case, user)
    _check_revision(case, revision)
    maximum = settings.MAX_UPLOAD_BYTES
    raw = file.file.read(maximum + 1)
    if len(raw) > maximum:
        raise HTTPException(status_code=413, detail="Ảnh quá lớn")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            media = _IMAGE_FORMATS.get(image.format)
            if not media or image.width * image.height > 36_000_000:
                raise ValueError("Unsupported image")
            image.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as err:
        raise HTTPException(status_code=422, detail="Chọn ảnh JPEG, PNG hoặc WebP hợp lệ, tối đa 36 megapixel.") from err
    image_id = uuid4()
    extension, content_type = media
    key = f"demo-cases/{case_id}/{image_id}.{extension}"
    storage = _storage(request)
    try:
        storage.upload_image(key, raw, content_type)
    except Exception as err:
        raise HTTPException(status_code=503, detail="Chưa lưu được ảnh. Vui lòng thử lại.") from err
    item = case_repository.add_image(case_id, image_id, key, content_type, image_type, user, case["updated_at"])
    if item is None:
        try:
            storage.remove_image(key)
        except Exception:
            logger.warning("Chưa dọn được ảnh mô phỏng không gắn hồ sơ %s", image_id)
        raise HTTPException(status_code=409, detail="Hồ sơ đã thay đổi hoặc đã có đủ 12 ảnh.")
    return _image_view(case_id, item)


@router.get("/{case_id}/images/{image_id}/file")
def image_file(request: Request, case_id: UUID, image_id: UUID, user=Depends(case_user)):
    _case(case_id, user)
    item = _image(case_id, image_id)
    return Response(_read_image(request, item), media_type=item["content_type"],
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/{case_id}/submit")
def submit(case_id: UUID, payload: SubmitCase, user=Depends(case_user), revision: CaseRevision = None):
    case = _case(case_id, user)
    _editable(case, user)
    return _transition(case, "submitted", user, revision, note=payload.note.strip() or None)


def _reviewable(case_id, user):
    case = _case(case_id, user)
    if case["status"] not in ("submitted", "in_review"):
        raise HTTPException(status_code=409, detail="Hồ sơ cần được gửi cho bác sĩ trước khi xử lý.")
    return case


@router.post("/{case_id}/start-review", dependencies=[Depends(require_doctor)])
def start_review(case_id: UUID, user=Depends(case_user), revision: CaseRevision = None):
    case = _reviewable(case_id, user)
    if case["status"] == "in_review":
        return case
    return _transition(case, "in_review", user, revision)


@router.post("/{case_id}/request-supplement", dependencies=[Depends(require_doctor)])
def request_supplement(case_id: UUID, payload: RequestSupplement, user=Depends(case_user), revision: CaseRevision = None):
    return _transition(_reviewable(case_id, user), "needs_info", user, revision, note=payload.note)


@router.post("/{case_id}/complete", dependencies=[Depends(require_doctor)])
def complete(case_id: UUID, payload: CompleteCase, user=Depends(case_user), revision: CaseRevision = None):
    case = _reviewable(case_id, user)
    if payload.assessment == "label" and payload.label not in DERMALITENET_CLASSES:
        raise HTTPException(status_code=422, detail="Chọn nhãn cho nhận định đã xác định.")
    if payload.assessment != "label" and payload.label is not None:
        raise HTTPException(status_code=422, detail="Nhận định này dùng ghi chú thay cho nhãn.")
    return _transition(case, "completed", user, revision, note=payload.note, assessment=payload.assessment,
                       label=payload.label, next_action=payload.next_action)


async def _analyze(request, tasks, raw, item, case):
    from app.api.routers.predict import analyze_image

    return await analyze_image(request, tasks, raw, item["content_type"], "demo_case", case["submitted_by"],
                               stored_image_key=item["object_key"], case_image_id=item["id"])


@router.post("/{case_id}/images/{image_id}/predict", response_model=PredictResponse, dependencies=[Depends(require_doctor)])
async def predict_image(request: Request, tasks: BackgroundTasks, case_id: UUID, image_id: UUID, user=Depends(case_user)):
    case = await run_in_threadpool(_reviewable, case_id, user)
    item = await run_in_threadpool(_image, case_id, image_id)
    if item["image_type"] != "dermoscopic":
        raise HTTPException(status_code=422, detail="Chọn ảnh soi da để chạy AI.")
    raw = await run_in_threadpool(_read_image, request, item)
    return await _analyze(request, tasks, raw, item, case)
