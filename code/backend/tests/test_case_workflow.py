from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api.deps import get_current_user
from app.api.routers import cases
from app.repositories import case_repository


NURSE = {"id": 19, "username": "nurse-demo", "role": "nurse"}
DOCTOR = {"id": 34, "username": "doctor-demo", "role": "doctor"}
CASE_PAYLOAD = {
    "patient_code": "BN-DEMO-001",
    "lesion_location": "Cẳng tay trái",
    "referral_reason": "Hồ sơ mô phỏng",
}
NOW = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)


@pytest.fixture
def workflow(monkeypatch):
    identity = dict(NURSE)
    records, images, events, objects = {}, {}, {}, {}

    def create(patient_code, location, reason, user):
        key = uuid4()
        row = {
            "id": key, "case_code": "HS-DEMO-001", "patient_code": patient_code,
            "lesion_location": location, "referral_reason": reason,
            "submitted_by": user["id"], "submitted_by_name": user["username"],
            "status": "draft", "updated_at": NOW,
        }
        records[key] = row
        events[key] = []
        return row

    def find(key, owner_id):
        row = records.get(key)
        if row is None:
            return None
        if owner_id is None:
            return row if row["status"] != "draft" else None
        return row if owner_id == row["submitted_by"] else None

    def list_visible(owner_id, status, search, limit, offset):
        rows = [row for key in records if (row := find(key, owner_id)) is not None]
        return rows, len(rows)

    def add(case_id, image_id, object_key, content_type, image_type, user, expected_updated_at):
        row = {"id": image_id, "created_at": NOW, "image_type": image_type}
        images[case_id, image_id] = {**row, "object_key": object_key, "content_type": content_type}
        return row

    def content(case_id):
        return ([
            {k: item[k] for k in ("id", "image_type", "created_at")}
            for (cid, _), item in images.items() if cid == case_id
        ], events[case_id])

    def transition(case_id, previous, target, user, *, expected_updated_at, **values):
        row = records[case_id]
        if row["status"] != previous or (target == "submitted" and not content(case_id)[0]):
            return None
        row["status"] = target
        if target == "needs_info":
            row["supplement_request"] = values["note"]
        elif target == "submitted":
            row["supplement_request"] = None
        elif target == "completed":
            row.update(clinical_assessment=values["assessment"], clinical_label=values["label"],
                       clinical_note=values["note"], next_action=values["next_action"],
                       reviewed_by=user["username"], reviewed_at=NOW)
        events[case_id].append({"event": target, "actor": user["username"], "note": values.get("note"), "created_at": NOW})
        return row

    async def fail_ai(*_):
        raise cases.HTTPException(status_code=503, detail="Model chưa sẵn sàng")

    monkeypatch.setattr(case_repository, "create_case", create)
    monkeypatch.setattr(case_repository, "get_case", find)
    monkeypatch.setattr(case_repository, "list_cases", list_visible)
    monkeypatch.setattr(case_repository, "add_image", add)
    monkeypatch.setattr(case_repository, "case_content", content)
    monkeypatch.setattr(case_repository, "get_image", lambda cid, iid: images.get((cid, iid)))
    monkeypatch.setattr(case_repository, "transition", transition)
    monkeypatch.setattr(cases, "_analyze", fail_ai)

    def upload(key, raw, content_type):
        objects[key] = (raw, content_type)

    app = FastAPI()
    app.include_router(cases.router)
    app.dependency_overrides[get_current_user] = lambda: identity
    app.state.storage = SimpleNamespace(
        upload_image=upload, get_object=objects.__getitem__, remove_image=objects.pop,
    )
    return TestClient(app), identity


def _photo(client, target, kind="dermoscopic"):
    buf = BytesIO()
    Image.new("RGB", (4, 4), "teal").save(buf, "PNG")
    return client.post(target + "/images", files={"file": ("sample.png", buf.getvalue(), "image/png")},
                       data={"image_type": kind})


def test_demo_code_and_nurse_only_intake(workflow):
    client, identity = workflow
    assert client.post("/cases", json={**CASE_PAYLOAD, "patient_code": "real-id"}).status_code == 422
    identity.update(DOCTOR)
    assert client.post("/cases", json=CASE_PAYLOAD).status_code == 403


def test_supplement_and_completion_keep_case_id_and_allow_unavailable_ai(workflow):
    client, identity = workflow
    created = client.post("/cases", json=CASE_PAYLOAD)
    assert created.status_code == 201
    target = "/cases/" + created.json()["id"]
    assert client.post(target + "/submit", json={}).status_code == 409
    original = _photo(client, target, "closeup")
    assert original.status_code == 201
    identity.update(DOCTOR)
    assert client.get(target).status_code == 404
    identity.update(NURSE)
    assert client.post(target + "/submit", json={}).json()["status"] == "submitted"
    assert client.post(target + "/start-review").status_code == 403

    identity.update(DOCTOR)
    assert client.get(target).json()["case_code"] == "HS-DEMO-001"
    image_id = original.json()["id"]
    assert client.post(f"{target}/images/{image_id}/predict").status_code == 422
    assert client.post(target + "/start-review").json()["status"] == "in_review"
    reason = {"note": "Bổ sung ảnh soi da mẫu."}
    assert client.post(target + "/request-supplement", json=reason).json()["status"] == "needs_info"

    identity.update(NURSE)
    assert client.get(target).json()["supplement_request"] == reason["note"]
    second = _photo(client, target)
    assert second.status_code == 201
    assert client.post(target + "/submit", json={}).json()["status"] == "submitted"

    identity.update(DOCTOR)
    assert client.post(f"{target}/images/{second.json()['id']}/predict").status_code == 503
    complete = {"assessment": "inconclusive", "note": "Kết quả mô phỏng.", "next_action": "in_person"}
    response = client.post(target + "/complete", json={**complete, "label": "mel"})
    assert response.status_code == 422
    response = client.post(target + "/complete", json=complete)
    assert response.json()["status"] == "completed"

    identity.update(NURSE)
    detail = client.get(target).json()
    assert len(detail["images"]) == 2
    assert detail["reviewed_by"] == DOCTOR["username"]
    assert detail["next_action"] == "in_person"
    assert detail["id"] == created.json()["id"]
    assert "prediction_id" not in detail["images"][0]


def test_other_nurse_cannot_get_case_or_attachment(workflow):
    client, identity = workflow
    case = client.post("/cases", json=CASE_PAYLOAD).json()
    target = "/cases/" + case["id"]
    row = _photo(client, target).json()
    url = row["url"].removeprefix("/api")
    assert client.get(url).headers["cache-control"] == "private, no-store"
    identity["id"] = 77
    assert client.get("/cases").json()["total"] == 0
    assert client.get(target).status_code == 404
    assert client.get(url).status_code == 404


def test_doctor_analyzes_the_stored_dermoscopic_image(workflow, monkeypatch):
    client, identity = workflow
    target = "/cases/" + client.post("/cases", json=CASE_PAYLOAD).json()["id"]
    photo = _photo(client, target).json()
    assert client.post(target + "/submit", json={}).status_code == 200
    address = f"{target}/images/{photo['id']}/predict"
    assert client.post(address).status_code == 403
    identity.update(DOCTOR)

    async def successful_analysis(request, tasks, raw, image, case):
        assert raw[:8] == bytes.fromhex("89504e470d0a1a0a")
        assert image["object_key"].startswith(f"demo-cases/{case['id']}/")
        assert str(image["id"]) == photo["id"]
        return {
            "prediction_id": "pred_case_demo", "predicted_class": "nv", "confidence": 0.9,
            "entropy": 0.3, "confidence_margin": 0.8, "temperature": 1.0,
            "top_k": [{"class": "nv", "probability": 0.9}], "is_low_confidence": False,
            "model_version": "demo", "data_version": "demo", "latency_ms": 1,
            "gradcam_base64": "",
        }

    monkeypatch.setattr(cases, "_analyze", successful_analysis)
    response = client.post(address)
    assert response.status_code == 200
    assert response.json()["prediction_id"] == "pred_case_demo"
    assert client.get(target).json()["status"] == "submitted"


def test_stale_case_revision_is_rejected_before_changing_state(workflow):
    client, identity = workflow
    target = "/cases/" + client.post("/cases", json=CASE_PAYLOAD).json()["id"]
    assert _photo(client, target).status_code == 201
    assert client.post(target + "/submit", json={}).status_code == 200
    identity.update(DOCTOR)
    result = client.post(target + "/request-supplement", json={"note": "Ảnh mới"},
                         headers={"X-Case-Revision": "2025-01-01T00:00:00Z"})
    assert result.status_code == 409
    assert client.get(target).json()["status"] == "submitted"
