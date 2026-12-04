from contextlib import nullcontext

import pytest

from app.services import prefect_trigger
from app.services import retrain_service


@pytest.fixture(autouse=True)
def workspace(monkeypatch):
    monkeypatch.setattr(retrain_service.ingest_service, "workspace_lease", lambda: nullcontext(True))


def test_with_retry_returns_after_transient_failures(monkeypatch):
    attempts = []
    monkeypatch.setattr(retrain_service.time, "sleep", lambda _seconds: None)

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError("temporary")
        return "ok"

    assert retrain_service._with_retry(flaky, retries=2, delay=0) == "ok"
    assert len(attempts) == 3


def test_with_retry_raises_last_error(monkeypatch):
    monkeypatch.setattr(retrain_service.time, "sleep", lambda _seconds: None)

    with pytest.raises(RuntimeError, match="permanent"):
        retrain_service._with_retry(lambda: (_ for _ in ()).throw(RuntimeError("permanent")), retries=1, delay=0)


def test_run_promotes_candidate_only_when_gate_passes(monkeypatch):
    production = {"version": 1, "tag": "v1", "metrics": {"macro_f1": 0.7}}
    candidate = {"version": 2, "tag": "v2", "metrics": {"macro_f1": 0.8}}
    promoted = []
    recorded = []

    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "artifact", "promote_rules": []})
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 12)
    monkeypatch.setattr(retrain_service, "select_models", lambda: (production, candidate))
    monkeypatch.setattr(retrain_service, "run_gate", lambda *_args: {"passed": True, "checks": []})
    monkeypatch.setattr(retrain_service, "promote", lambda version: promoted.append(version))
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", lambda row: recorded.append(row))

    result = retrain_service.run("S1")

    assert result["promoted"] is True
    assert promoted == [2]
    assert recorded[0]["trigger_reason"] == "S1"
    assert recorded[0]["gate_passed"] is True


def test_run_records_no_candidate_without_promoting(monkeypatch):
    production = {"version": 1, "tag": "v1", "metrics": {"macro_f1": 0.7}}
    recorded = []

    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "artifact"})
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 4)
    monkeypatch.setattr(retrain_service, "select_models", lambda: (production, None))
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", lambda row: recorded.append(row))

    result = retrain_service.run("manual")

    assert result["status"] == "no_candidate"
    assert result["candidate"] is None
    assert recorded[0]["promoted"] is False


def test_trigger_does_not_start_duplicate_work_when_prefect_response_is_lost(monkeypatch):
    monkeypatch.setattr(
        prefect_trigger, "trigger_retraining",
        lambda _reason: (_ for _ in ()).throw(ConnectionError("offline")),
    )
    monkeypatch.setattr(retrain_service, "run", lambda *_: pytest.fail("must not train via API fallback"))
    with pytest.raises(RuntimeError, match="Prefect"):
        retrain_service.trigger("manual")


@pytest.mark.parametrize("reason", ["manual", "S1", "S4"])
def test_unsynced_ingest_stops_any_smoke_run(reason, monkeypatch):
    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 0)
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "smoke"})
    monkeypatch.setattr(retrain_service.ingest_service, "ingest_locked",
                        lambda: {"blocked": True, "dvc": "push_error", "data_version": None})
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", lambda row: None)
    monkeypatch.setattr(retrain_service, "train_candidate", lambda *_: pytest.fail("uncommitted data"))
    assert retrain_service.run(reason)["status"] == "preflight_failed"


def test_retrain_does_not_promote_when_comparable_metrics_are_unavailable(monkeypatch):
    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 0)
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "artifact"})
    monkeypatch.setattr(retrain_service, "select_models",
                        lambda: ({"version": 1, "tag": "prod"}, {"version": 2, "tag": "candidate"}))
    monkeypatch.setattr(retrain_service, "run_gate",
                        lambda *_: (_ for _ in ()).throw(ValueError("validation unavailable")))
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", lambda row: None)
    monkeypatch.setattr(retrain_service, "promote", lambda *_: pytest.fail("unsafe promote"))
    assert retrain_service.run("manual")["status"] == "evaluation_failed"


def test_failed_automatic_smoke_is_not_retried_on_same_snapshot(monkeypatch):
    attempts = []
    state = {}
    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 0)
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", lambda _row: None)
    monkeypatch.setattr(retrain_service, "train_candidate", lambda reason: attempts.append(reason) or {})
    monkeypatch.setattr(retrain_service.ingest_service, "ingest_locked", lambda: {"data_version": "same"})
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "smoke"})
    monkeypatch.setattr(retrain_service.config_repository, "get_value", state.get)
    monkeypatch.setattr(retrain_service.config_repository, "get_last_trained_data_version", lambda: None)
    monkeypatch.setattr(retrain_service.config_repository, "set_config",
                        lambda value, *, key, updated_by: state.update({key: value}))

    assert retrain_service.run("S2")["status"] == "train_failed"
    assert retrain_service.run("S3")["status"] == "skip_no_new_data"
    assert retrain_service.run("S4")["status"] == "skip_no_new_data"
    assert retrain_service.run("manual")["status"] == "train_failed"
    assert attempts == ["S2", "manual"]


def test_admin_publish_skips_gate_and_records_operator(monkeypatch):
    production = {"version": 10, "tag": "live", "stage": "Production"}
    candidate = {"version": 1, "tag": "notebook", "stage": "Staging"}
    published = []
    recorded = []
    monkeypatch.setattr(retrain_service.mlflow_service, "list_versions", lambda: [candidate, production])
    monkeypatch.setattr(retrain_service, "gather_reviewed", lambda: 3)
    monkeypatch.setattr(retrain_service, "run_gate", lambda *_: pytest.fail("manual publish must skip evaluation"))
    monkeypatch.setattr(retrain_service, "promote",
                        lambda version, *, verify_load: published.append((version, verify_load)))
    monkeypatch.setattr(retrain_service.run_repository, "insert_run", recorded.append)

    result = retrain_service.publish_registered(1, actor="admin-a")

    assert published == [(1, True)]
    assert result["status"] == "done" and result["promoted"] is True
    assert result["production"] == production and result["candidate"] == candidate
    assert recorded[0]["mode"] == "direct" and recorded[0]["gate_passed"] is None
    assert recorded[0]["detail"]["published_by"] == "admin-a"
