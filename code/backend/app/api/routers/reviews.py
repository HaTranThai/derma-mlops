from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import require_doctor
from app.api.routers.predictions import ReviewStatus, prediction_page
from app.api.schemas import PredictionList, ReviewConfirmation, ReviewList, ReviewRecord, SubmitReviewRequest
from app.repositories import prediction_repository, review_repository
from app.services.checkpoint_service import DERMALITENET_CLASSES

router = APIRouter(dependencies=[Depends(require_doctor)])


@router.get("/reviews/queue", response_model=PredictionList)
def review_queue(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: ReviewStatus = "all",
    q: str = Query("", max_length=40),
):
    return prediction_page(page, limit, status, q)


@router.post("/reviews", status_code=201, response_model=ReviewConfirmation)
def submit_review(payload: SubmitReviewRequest, user=Depends(require_doctor)):
    if payload.review_label not in DERMALITENET_CLASSES:
        raise HTTPException(status_code=400, detail="Nhãn xác nhận không hợp lệ")
    if prediction_repository.get_prediction(payload.prediction_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ để duyệt")
    review = review_repository.submit_review(payload.prediction_id, payload.review_label, user["username"])
    if review is None:
        raise HTTPException(status_code=409, detail="Hồ sơ đã có nhãn xác nhận. Hãy tải lại để xem kết quả.")
    return review


@router.get("/reviews", response_model=ReviewList)
def list_reviews(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    rows = review_repository.list_reviews(limit, (page - 1) * limit)
    items = [
        ReviewRecord(
            prediction_id=row["prediction_id"],
            review_label=row["review_label"],
            review_status=row["review_status"],
            reviewer=row["reviewer"],
            reviewed_at=row["reviewed_at"],
            predicted_class=row["predicted_class"],
            confidence=row["confidence"],
            image_url=f"/api/img/{row['prediction_id']}",
        )
        for row in rows
    ]
    return ReviewList(items=items, total=review_repository.count_reviews(), page=page, limit=limit)
