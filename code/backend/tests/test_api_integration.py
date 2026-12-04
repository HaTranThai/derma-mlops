from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.routers import admin, health, monitoring, predictions, reviews
from app.repositories import monitoring_repository, prediction_repository, review_repository


NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
PREDICTION = {
    "prediction_id": "pred_x", "created_at": NOW,
    "image_key": "pred_x.jpg", "predicted_class": "mel", "confidence": 0.99,
    "prediction_entropy": None, "confidence_margin": None, "temperature": 1.0,
    "top_k": [], "latency_ms": 32, "model_version": "dermalitenet_v2", "data_version": "v1",
    "is_low_confidence": False, "review_status": "pending", "review_label": None,
    "reviewer": None, "reviewed_at": None,
}
STATS = {
    "window": 200, "total": 0, "avg_confidence": 0.0,
    "avg_prediction_entropy": 0.0, "avg_confidence_margin": 0.0,
    "avg_latency_ms": 0.0,
    "low_confidence_rate": 0.0, "drift_rate": 0.0, "input_quality_anomaly_rate": 0.0,
    "population_drift_psi": 0.0, "population_drift_level": "none",
    "class_distribution": [], "review_queue": 0,
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(prediction_repository, "list_predictions", lambda *_a, **_k: ([PREDICTION], 1))
    monkeypatch.setattr(
        prediction_repository, "get_prediction",
        lambda pid, owner_id=None: PREDICTION if pid == "pred_x" and owner_id in (None, 7) else None,
    )
    monkeypatch.setattr(
        review_repository, "submit_review",
        lambda pid, label, reviewer: {
            "prediction_id": pid, "review_label": label, "reviewer": reviewer, "reviewed_at": NOW,
        },
    )
    monkeypatch.setattr(monitoring_repository, "summary", lambda window: {**STATS, "window": window})

    app = FastAPI()
    app.dependency_overrides[get_current_user] = lambda: {"username": "doctor-a", "role": "doctor", "id": 5}
    app.include_router(health.router)
    app.include_router(predictions.router)
    app.include_router(reviews.router)
    app.include_router(monitoring.router)
    app.state.model_service = SimpleNamespace(model_version="dermalitenet_v2")
    app.state.storage = SimpleNamespace(get_object=lambda key: (b"image", "image/jpeg"))
    return TestClient(app)


def test_health_returns_model_version(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["model_version"] == "dermalitenet_v2"


def test_review_queue_includes_high_confidence_predictions(client, monkeypatch):
    calls = []

    def list_predictions(limit, offset, **filters):
        calls.append((limit, offset, filters))
        return [PREDICTION], 1

    monkeypatch.setattr(prediction_repository, "list_predictions", list_predictions)
    res = client.get("/reviews/queue?page=2&limit=3&status=all&q=pred")
    assert res.status_code == 200
    assert res.json()["items"][0]["confidence"] == 0.99
    assert calls == [(3, 3, {"owner_id": None, "status": "all", "search": "pred"})]


def test_monitoring_stats_exposes_psi_to_admin(client):
    client.app.dependency_overrides[get_current_user] = lambda: {"username": "admin", "role": "admin"}
    res = client.get("/monitoring/stats")
    assert res.status_code == 200
    assert "population_drift_psi" in res.json()


@pytest.mark.parametrize("query, status, expected_version", [("", 200, 11), ("?version=4", 200, 4), ("?version=99", 404, None)])
def test_gate_preview_compares_selected_version_without_changing_default(client, monkeypatch, query, status, expected_version):
    client.app.include_router(admin.router)
    client.app.dependency_overrides[get_current_user] = lambda: {"username": "admin", "role": "admin"}
    versions = [
        {"version": 1, "stage": "Production", "metrics": {"macro_f1": 0.5}},
        {"version": 4, "stage": "Archived", "metrics": {"macro_f1": 0.6}},
        {"version": 11, "stage": "Staging", "metrics": {"macro_f1": 0.7}},
    ]
    monkeypatch.setattr(admin.mlflow_service, "list_versions", lambda: versions)
    monkeypatch.setattr(admin.config_repository, "get_config", lambda: {
        "promote_rules": [{"metric": "macro_f1", "rule": "not_worse"}],
    })
    response = client.get(f"/admin/gate{query}")
    assert response.status_code == status
    if expected_version is not None:
        data = response.json()
        assert data["production"]["version"] == 1
        assert data["candidate"]["version"] == expected_version
        assert data["gate"]["passed"] is True
        assert client.get("/admin/gate").json()["candidate"]["version"] == 11


def test_review_rejects_invalid_label(client):
    res = client.post("/reviews", json={"prediction_id": "pred_x", "review_label": "NOT_A_CLASS"})
    assert res.status_code == 400


def test_review_uses_signed_identity_and_accepts_corrected_label(client):
    res = client.post("/reviews", json={
        "prediction_id": "pred_x", "review_label": "nv", "reviewer": "other-user",
    })
    assert res.status_code == 201
    assert res.json()["review_label"] == "nv"
    assert res.json()["reviewer"] == "doctor-a"


def test_review_reports_conflict_on_finalized_label(client, monkeypatch):
    monkeypatch.setattr(review_repository, "submit_review", lambda *_: None)
    res = client.post("/reviews", json={"prediction_id": "pred_x", "review_label": "nv"})
    assert res.status_code == 409


@pytest.mark.parametrize("role", ["nurse", "admin"])
def test_review_is_doctor_only(client, role):
    client.app.dependency_overrides[get_current_user] = lambda: {"username": "test", "role": role, "id": 7}
    assert client.get("/reviews/queue").status_code == 403
    assert client.post("/reviews", json={"prediction_id": "pred_x", "review_label": "mel"}).status_code == 403


def test_nurse_history_and_images_are_scoped_to_owner(client, monkeypatch):
    client.app.dependency_overrides[get_current_user] = lambda: {"username": "nurse-b", "role": "nurse", "id": 8}
    filters = []

    def no_other_users(limit, offset, **values):
        filters.append(values)
        return [], 0

    monkeypatch.setattr(prediction_repository, "list_predictions", no_other_users)
    assert client.get("/predictions?status=pending").json()["total"] == 0
    assert filters == [{"owner_id": 8, "status": "pending", "search": ""}]
    assert client.get("/predictions/pred_x/image").status_code == 404

    client.app.dependency_overrides[get_current_user] = lambda: {"username": "nurse-a", "role": "nurse", "id": 7}
    res = client.get("/predictions/pred_x/image")
    assert res.status_code == 200 and res.content == b"image"
    assert res.headers["cache-control"] == "private, no-store"


def test_image_requires_authentication(client):
    client.app.dependency_overrides.clear()
    assert client.get("/predictions/pred_x/image").status_code == 401
