import pytest

from app.services import prefect_trigger
from app.services import retrain_service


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


def test_trigger_falls_back_when_prefect_is_unavailable(monkeypatch):
    monkeypatch.setattr(retrain_service.pool, "open", lambda: None)
    monkeypatch.setattr(retrain_service.config_repository, "get_config", lambda: {"mode": "artifact"})
    monkeypatch.setattr(
        prefect_trigger,
        "trigger_retraining",
        lambda _reason: (_ for _ in ()).throw(ConnectionError("offline")),
    )
    monkeypatch.setattr(retrain_service, "run", lambda reason: {"status": "done", "reason": reason})

    result = retrain_service.trigger("manual")

    assert result["via"] == "fallback"
    assert result["result"]["reason"] == "manual"
