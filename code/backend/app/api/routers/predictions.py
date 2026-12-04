from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.deps import get_current_user
from app.api.schemas import PredictionList, PredictionRecord
from app.repositories import prediction_repository

router = APIRouter()
ReviewStatus = Literal["all", "pending", "reviewed"]


def _owner_id(user):
    return user["id"] if user["role"] == "nurse" else None


def prediction_page(page, limit, status, search, owner_id=None):
    rows, total = prediction_repository.list_predictions(
        limit, (page - 1) * limit, owner_id=owner_id, status=status, search=search.strip()
    )
    return PredictionList(items=[_to_record(row) for row in rows], total=total, page=page, limit=limit)


@router.get("/predictions", response_model=PredictionList)
def list_predictions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: ReviewStatus = "all",
    q: str = Query("", max_length=40),
    user=Depends(get_current_user),
):
    return prediction_page(page, limit, status, q, _owner_id(user))


def _get_visible_prediction(prediction_id, user):
    row = prediction_repository.get_prediction(prediction_id, owner_id=_owner_id(user))
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ")
    return row


@router.get("/predictions/{prediction_id}", response_model=PredictionRecord)
def get_prediction(prediction_id: str, user=Depends(get_current_user)):
    return _to_record(_get_visible_prediction(prediction_id, user))


@router.get("/predictions/{prediction_id}/image")
def prediction_image(request: Request, prediction_id: str, user=Depends(get_current_user)):
    storage = request.app.state.storage
    row = _get_visible_prediction(prediction_id, user)
    if storage is None:
        raise HTTPException(status_code=503, detail="Kho ảnh chưa sẵn sàng")
    try:
        data, content_type = storage.get_object(row["image_key"])
    except Exception as err:
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh") from err
    if content_type not in {"image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp", "image/tiff"}:
        content_type = "application/octet-stream"
    return Response(content=data, media_type=content_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


def _to_record(row):
    return PredictionRecord(
        prediction_id=row["prediction_id"],
        created_at=row["created_at"],
        predicted_class=row["predicted_class"],
        confidence=row["confidence"],
        entropy=row["prediction_entropy"],
        confidence_margin=row["confidence_margin"],
        temperature=row["temperature"],
        top_k=row["top_k"],
        latency_ms=row["latency_ms"],
        model_version=row["model_version"],
        data_version=row["data_version"],
        is_low_confidence=row["is_low_confidence"],
        image_url=f"/api/img/{row['prediction_id']}",
        review_status=row["review_status"],
        review_label=row["review_label"],
        reviewer=row["reviewer"],
        reviewed_at=row["reviewed_at"],
    )
