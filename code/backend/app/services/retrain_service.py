import logging
import time

from app.db.database import pool
from app.repositories import config_repository, review_repository, run_repository
from app.services import ingest_service, mlflow_service

logger = logging.getLogger("retraining")


def _with_retry(func, retries=2, delay=2):
    for attempt in range(retries + 1):
        try:
            return func()
        except Exception as err:
            if attempt == retries:
                raise
            logger.warning("Task thất bại (lần %s): %s", attempt + 1, err)
            time.sleep(delay)


def gather_reviewed():
    return _with_retry(review_repository.count_reviews)


def select_models():
    return mlflow_service.get_production(), mlflow_service.get_candidate()


def run_gate(production, candidate, rules):
    from app.services import model_store, trainer

    rules = rules or mlflow_service.PROMOTE_RULES
    candidate_metrics = trainer.evaluate_checkpoint_on_val(mlflow_service.load_version_checkpoint(candidate["version"]))
    if not candidate_metrics:
        raise ValueError("Thiếu kết quả đánh giá candidate trên validation hệ thống")
    if any(mlflow_service._metric_value(candidate_metrics, rule["metric"]) is None for rule in rules):
        raise ValueError("Candidate thiếu metric hợp lệ")
    active = model_store.production_metadata()
    if active and production and active.get("version") != production["version"]:
        raise ValueError("MLflow và MinIO đang khác phiên bản Production. Cần đối soát trước khi promote.")
    try:
        previous = model_store.load_production_checkpoint(active)
    except model_store.S3Error as err:
        if err.code != "NoSuchKey" or production is not None or active:
            raise
        previous = None
    if previous is None:
        minimum_rules = [rule for rule in rules if rule["rule"] == "min"]
        if not minimum_rules:
            raise ValueError("Cần ít nhất một ngưỡng tuyệt đối để khởi tạo Production")
        gate = mlflow_service.evaluate_gate({}, candidate_metrics, minimum_rules)
    else:
        baseline = trainer.evaluate_checkpoint_on_val(previous)
        if not baseline or any(mlflow_service._metric_value(baseline, rule["metric"]) is None for rule in rules):
            raise ValueError("Production thiếu metric hợp lệ trên validation hệ thống")
        gate = mlflow_service.evaluate_gate(baseline, candidate_metrics, rules)
    return {**gate, "metrics_source": "system_val"}


def promote(version, *, verify_load=False):
    mlflow_service.promote_version(version, verify_load=verify_load)


def train_candidate(trigger_reason="manual"):
    from app.services import trainer

    return trainer.train_smoke(config_repository.get_config(), trigger_reason)


def trigger(trigger_reason="manual"):
    from app.services import prefect_trigger

    try:
        run_info = prefect_trigger.trigger_retraining(trigger_reason)
    except Exception as err:
        raise RuntimeError("Chưa nhận được xác nhận từ Prefect. Kiểm tra Flow Runs trước khi thử lại.") from err
    return {"status": "triggered", "via": "prefect", "run": run_info}


def _record(trigger_reason, mode, reviewed, status, *, production=None, candidate=None,
            gate=None, promoted=False, **detail):
    result = {"status": status, "reviewed_count": reviewed, "production": production, "candidate": candidate,
              "gate": gate, "promoted": promoted, **detail}
    run_repository.insert_run({
        "trigger_reason": trigger_reason, "mode": mode, "reviewed_count": reviewed,
        "production_tag": production["tag"] if production else None,
        "candidate_tag": candidate["tag"] if candidate else None,
        "gate_passed": gate["passed"] if gate is not None else None,
        "promoted": promoted,
        "detail": result,
    })
    return result


def _evaluate_and_release(trigger_reason, mode, reviewed, production, candidate, rules, **detail):
    if candidate is None or production is None:
        return _record(trigger_reason, mode, reviewed, "no_candidate", production=production,
                       candidate=candidate, **detail)
    try:
        gate = run_gate(production, candidate, rules)
    except Exception as err:
        logger.warning("Gate không đủ điều kiện đánh giá: %s", err)
        return _record(trigger_reason, mode, reviewed, "evaluation_failed",
                       production=production, candidate=candidate, error=str(err), **detail)
    if gate["passed"]:
        try:
            promote(candidate["version"])
        except Exception as err:
            logger.warning("Phát hành thất bại: %s", err)
            return _record(trigger_reason, mode, reviewed, "publish_failed",
                           production=production, candidate=candidate, gate=gate, error=str(err), **detail)
    return _record(trigger_reason, mode, reviewed, "done",
                   production=production, candidate=candidate, gate=gate, promoted=gate["passed"], **detail)


def run(trigger_reason="manual"):
    pool.open()
    config = config_repository.get_config()
    mode = config.get("mode", "artifact")
    reviewed = gather_reviewed()
    with ingest_service.workspace_lease() as locked:
        if not locked:
            return _record(trigger_reason, mode, reviewed, "busy")
        trained = None
        if mode == "smoke":
            try:
                ingest = ingest_service.ingest_locked()
            except Exception as err:
                return _record(trigger_reason, mode, reviewed, "preflight_failed", error=str(err))
            data_version = ingest.get("data_version")
            if ingest.get("blocked") or not data_version:
                return _record(trigger_reason, mode, reviewed, "preflight_failed", ingest=ingest)
            if trigger_reason != "manual":
                attempt_key = "last_auto_smoke_attempt"
                last_attempt = config_repository.get_value(attempt_key, {})
                if data_version in (config_repository.get_last_trained_data_version(), last_attempt.get("dv")):
                    return _record(trigger_reason, mode, reviewed, "skip_no_new_data", data_version=data_version)
                config_repository.set_config({"dv": data_version}, key=attempt_key, updated_by="retrain")
            try:
                trained = train_candidate(trigger_reason)
                if trained.get("data_version") != data_version:
                    raise ValueError("Snapshot huấn luyện không khớp preflight")
            except Exception as err:
                return _record(trigger_reason, mode, reviewed, "train_failed", error=str(err))
            candidate = trained["best"]
            production = mlflow_service.get_production()
        else:
            production, candidate = select_models()
        result = _evaluate_and_release(trigger_reason, mode, reviewed, production, candidate,
                                       config.get("promote_rules"), trained=trained)
        if trained and result["status"] == "done":
            config_repository.set_last_trained_data_version(trained["data_version"])
        return result


def publish_registered(version, actor):
    with ingest_service.workspace_lease() as locked:
        if not locked:
            return {"status": "busy"}
        versions = mlflow_service.list_versions()
        candidate = next((item for item in versions
                          if item["version"] == version and item["stage"] == "Staging"), None)
        if candidate is None:
            return {"status": "no_candidate"}
        production = next((item for item in versions if item["stage"] == "Production"), None)
        reviewed = gather_reviewed()
        try:
            promote(version, verify_load=True)
        except Exception as err:
            logger.warning("Phát hành trực tiếp v%s thất bại: %s", version, err)
            return _record("admin_publish", "direct", reviewed, "publish_failed", production=production,
                           candidate=candidate, published_by=actor, error=str(err))
        return _record("admin_publish", "direct", reviewed, "done", production=production,
                       candidate=candidate, published_by=actor, promoted=True)
