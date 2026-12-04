from types import SimpleNamespace

import pytest

from app.services import mlflow_service, model_store, retrain_service


@pytest.fixture
def registry(monkeypatch):
    transitions = []
    candidate = SimpleNamespace(tags={"version_tag": "new"}, current_stage="Staging")
    run = SimpleNamespace(data=SimpleNamespace(params={"architecture": "dermalitenet"}, metrics={}))

    def transition(_name, version, stage, *, archive_existing_versions):
        assert archive_existing_versions is False
        transitions.append((version, stage))

    client = SimpleNamespace(
        search_model_versions=lambda _filter: [SimpleNamespace(version="1", current_stage="Production")],
        transition_model_version_stage=transition,
    )
    monkeypatch.setattr(mlflow_service, "_client", lambda: client)
    monkeypatch.setattr(mlflow_service, "_version_checkpoint_bytes", lambda version: (b"data", candidate, run))
    return transitions


def test_weight_upload_failure_does_not_move_registry(registry, monkeypatch):
    def unavailable(*args):
        raise OSError("MinIO offline")

    monkeypatch.setattr(model_store, "prepare_production", unavailable)
    with pytest.raises(OSError):
        mlflow_service.promote_version(2)
    assert registry == []


def test_direct_publish_rejects_unloadable_checkpoint_before_moving_registry(registry, monkeypatch):
    from app.services import model_service

    monkeypatch.setattr(model_store, "production_metadata", lambda: {"version": 1})
    monkeypatch.setattr(model_store, "prepare_production", lambda *_: {"model_key": "new"})

    def unusable(*, production_metadata):
        assert production_metadata["model_key"] == "new"
        raise ValueError("incompatible weights")

    monkeypatch.setattr(model_service, "ModelService", unusable)
    with pytest.raises(ValueError, match="incompatible weights"):
        mlflow_service.promote_version(2, verify_load=True)
    assert registry == []


def test_pointer_failure_restores_previous_registry_and_candidate(registry, monkeypatch):
    monkeypatch.setattr(model_store, "prepare_production", lambda *_: {"model_key": "new"})
    monkeypatch.setattr(model_store, "activate_production",
                        lambda *_: (_ for _ in ()).throw(OSError("write failed")))
    monkeypatch.setattr(model_store, "production_metadata", lambda: {"model_key": "old"})
    with pytest.raises(RuntimeError, match="giữ phiên bản"):
        mlflow_service.promote_version(2)
    assert registry == [("1", "Staging"), ("2", "Production"), ("2", "Staging"), ("1", "Production")]


def test_lost_ack_preserves_success_when_new_pointer_is_visible(registry, monkeypatch):
    monkeypatch.setattr(model_store, "prepare_production", lambda *_: {"model_key": "new"})
    monkeypatch.setattr(model_store, "activate_production",
                        lambda *_: (_ for _ in ()).throw(TimeoutError("lost acknowledgement")))
    monkeypatch.setattr(model_store, "production_metadata", lambda: {"model_key": "new"})
    mlflow_service.promote_version(2)
    assert registry == [("1", "Staging"), ("2", "Production")]


def test_publish_moves_displaced_versions_to_staging(registry, monkeypatch):
    client = mlflow_service._client()
    monkeypatch.setattr(client, "search_model_versions", lambda _: [
        SimpleNamespace(version="1", current_stage="Production"),
        SimpleNamespace(version="2", current_stage="Staging"),
        SimpleNamespace(version="3", current_stage="Production"),
        SimpleNamespace(version="4", current_stage="Archived"),
    ])
    monkeypatch.setattr(model_store, "prepare_production", lambda *_: {"model_key": "new"})
    activated = []
    monkeypatch.setattr(model_store, "activate_production", activated.append)

    mlflow_service.promote_version(2)

    assert registry == [("1", "Staging"), ("3", "Staging"), ("2", "Production")]
    assert activated == [{"model_key": "new"}]


def test_registry_failure_restores_previous_production_before_activating_pointer(registry, monkeypatch):
    client = mlflow_service._client()
    transition = client.transition_model_version_stage

    def lose_ack(name, version, stage, **options):
        transition(name, version, stage, **options)
        if (version, stage) == ("2", "Production"):
            raise TimeoutError("lost acknowledgement")

    monkeypatch.setattr(client, "transition_model_version_stage", lose_ack)
    monkeypatch.setattr(model_store, "prepare_production", lambda *_: {"model_key": "new"})
    monkeypatch.setattr(model_store, "activate_production", lambda _: pytest.fail("registry change failed"))

    with pytest.raises(RuntimeError, match="giữ phiên bản"):
        mlflow_service.promote_version(2)

    assert registry == [("1", "Staging"), ("2", "Production"), ("2", "Staging"), ("1", "Production")]


def test_gate_compares_registered_candidate_to_actual_serving_checkpoint(monkeypatch):
    from app import services

    evaluated = []

    def evaluate(checkpoint):
        evaluated.append(checkpoint)
        return {"macro_f1": .75 if checkpoint == "stage" else .68, "melanoma_recall": .61, "accuracy": .81}

    monkeypatch.setattr(services, "trainer", SimpleNamespace(evaluate_checkpoint_on_val=evaluate), raising=False)
    monkeypatch.setattr(mlflow_service, "load_version_checkpoint", lambda version: "stage" if version == 2 else "wrong")
    monkeypatch.setattr(model_store, "production_metadata", lambda: {"version": 1})
    monkeypatch.setattr(model_store, "load_production_checkpoint", lambda metadata: "active")
    gate = retrain_service.run_gate({"version": 1}, {"version": 2}, None)
    assert evaluated == ["stage", "active"]
    assert gate["passed"] and gate["metrics_source"] == "system_val"
