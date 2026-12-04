import io
import logging
import os
import tempfile

import mlflow
from mlflow.tracking import MlflowClient

from app.core.config import settings

logger = logging.getLogger("mlflow_service")

mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)

MODEL_NAME = settings.MLFLOW_MODEL_NAME

PROMOTE_RULES = [
    {"metric": "macro_f1", "rule": "not_worse", "margin": 0.005},
    {"metric": "melanoma_recall", "rule": "not_worse"},
    {"metric": "melanoma_recall", "rule": "min", "min": 0.40},
    {"metric": "accuracy", "rule": "tolerance", "max_drop": 0.02},
]


def _client():
    return MlflowClient(tracking_uri=settings.MLFLOW_TRACKING_URI)


def _ensure_registered_model(client):
    try:
        client.get_registered_model(MODEL_NAME)
    except Exception:
        client.create_registered_model(MODEL_NAME)


def seed_models():
    if get_production() is not None:
        raise ValueError("Hệ thống đã có Production. Hãy đăng ký candidate để đánh giá.")
    if not os.path.isfile(settings.MODEL_PATH):
        raise FileNotFoundError("Chưa có checkpoint cục bộ. Hãy đăng ký checkpoint từ MinIO.")
    return [register_checkpoint(model_path=settings.MODEL_PATH, version_tag="bootstrap")]


def _version_checkpoint_bytes(version):
    client = _client()
    mv = client.get_model_version(MODEL_NAME, str(version))
    local_dir = mlflow.artifacts.download_artifacts(run_id=mv.run_id, artifact_path="model")
    pt_name = next(f for f in os.listdir(local_dir) if f.endswith(".pt"))
    with open(os.path.join(local_dir, pt_name), "rb") as handle:
        data = handle.read()
    run = client.get_run(mv.run_id)
    return data, mv, run


def load_version_checkpoint(version):
    import torch

    data, _, _ = _version_checkpoint_bytes(version)
    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=False)


def update_run_metrics(version, metrics):
    client = _client()
    mv = client.get_model_version(MODEL_NAME, str(version))
    for key, value in metrics.items():
        if isinstance(value, (int, float)):
            client.log_metric(mv.run_id, key, float(value))
    return mv.run_id


def register_candidate(run_id, version_tag="smoke", stage="Staging", trigger_reason="manual"):
    client = _client()
    _ensure_registered_model(client)
    version = client.create_model_version(
        name=MODEL_NAME,
        source=f"runs:/{run_id}/model",
        run_id=run_id,
        tags={"version_tag": version_tag, "trigger": trigger_reason},
    )
    client.transition_model_version_stage(MODEL_NAME, version.version, stage)
    if stage == "Staging":
        try:
            from app.services import model_store

            data, _, _ = _version_checkpoint_bytes(version.version)
            model_store.put_staging(version_tag, data)
        except Exception as err:
            logger.warning("Push staging -> models bucket loi: %s", err)
    return {"version": int(version.version), "tag": version_tag, "stage": stage}


def register_checkpoint(model_path=None, model_key=None, version_tag="dermalitenet"):
    """Register a trusted notebook artifact as Staging and re-evaluate on system val."""
    import torch

    from app.services import model_store, trainer
    from app.services.checkpoint_service import normalize_checkpoint

    if bool(model_path) == bool(model_key):
        raise ValueError("Cần truyền đúng một trong model_path hoặc model_key")
    if model_key:
        raw = model_store.get_bytes(model_key)
    else:
        with open(model_path, "rb") as handle:
            raw = handle.read()

    original = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=False)
    checkpoint = normalize_checkpoint(original)
    metrics = {}
    notebook_metrics = original.get("val_metrics", {}) if isinstance(original, dict) else {}
    metrics.update({
        key: float(value)
        for key, value in notebook_metrics.items()
        if isinstance(value, (int, float))
    })
    system_metrics = trainer.evaluate_checkpoint_on_val(original)
    if system_metrics:
        metrics.update(system_metrics)
    metrics["checkpoint_size_mb"] = round(len(raw) / 1024**2, 3)
    system_profile = trainer._system_profile()

    mlflow.set_experiment(settings.MLFLOW_EXPERIMENT)
    with tempfile.TemporaryDirectory() as folder:
        artifact_path = os.path.join(folder, f"model_{version_tag}.pt")
        with open(artifact_path, "wb") as handle:
            handle.write(raw)
        with mlflow.start_run(run_name=f"import_{version_tag}") as run:
            mlflow.log_params({
                "architecture": checkpoint["model_name"],
                "version": version_tag,
                "image_size": checkpoint["image_size"],
                "temperature": checkpoint["temperature"],
                "data_version": checkpoint["data_version"],
                "checkpoint_format": checkpoint["format"],
                "benchmark_device": system_profile["device"],
                "cpu_model": system_profile["cpu_model"],
                "logical_cpu_count": system_profile["logical_cpu_count"],
                "torch_threads": system_profile["torch_threads"],
            })
            if metrics:
                mlflow.log_metrics(metrics)
            mlflow.log_artifact(artifact_path, artifact_path="model")
            run_id = run.info.run_id

    candidate = register_candidate(
        run_id,
        version_tag=version_tag,
        stage="Staging",
        trigger_reason="notebook-import",
    )
    return {**candidate, "arch": checkpoint["model_name"], "metrics": metrics}


def get_candidate(versions=None):
    for item in reversed(list_versions() if versions is None else versions):
        if item["stage"] == "Staging":
            return item
    return None


def list_versions():
    client = _client()
    try:
        versions = client.search_model_versions(f"name='{MODEL_NAME}'")
    except Exception:
        return []
    result = []
    for mv in versions:
        metrics = {}
        arch = None
        try:
            run = client.get_run(mv.run_id)
            metrics = run.data.metrics
            arch = run.data.params.get("architecture")
        except Exception:
            pass
        result.append({
            "version": int(mv.version),
            "tag": mv.tags.get("version_tag"),
            "stage": mv.current_stage,
            "arch": arch,
            "trigger": mv.tags.get("trigger") or "upload",
            "created": mv.creation_timestamp,
            "metrics": metrics,
        })
    return sorted(result, key=lambda item: item["version"])


def _metric_value(metrics, key):
    value = metrics.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 <= value <= 1 else None


def evaluate_gate(production_metrics, candidate_metrics, rules=None):
    checks = []
    for rule in rules or PROMOTE_RULES:
        metric, kind = rule["metric"], rule["rule"]
        candidate = _metric_value(candidate_metrics, metric)
        production = _metric_value(production_metrics, metric)
        check = {"metric": metric, "rule": kind, "candidate": candidate, "production": production}
        valid = candidate is not None and (kind == "min" or production is not None)
        if kind == "min":
            threshold = rule.get("min", 0.0)
            check["floor"] = threshold
        elif kind == "tolerance":
            threshold = (production or 0.0) - rule.get("max_drop", 0.0)
        elif kind == "not_worse":
            threshold = (production or 0.0) + rule.get("margin", 0.0) - 1e-9
        else:
            raise ValueError(f"Quy tắc gate không hợp lệ: {kind}")
        check["passed"] = valid and candidate >= threshold
        checks.append(check)
    return {"passed": bool(checks) and all(check["passed"] for check in checks), "checks": checks}


def promote_version(version, *, verify_load=False):
    from app.services import model_store

    registry = _client()
    version = str(version)
    data, candidate, run = _version_checkpoint_bytes(version)
    previous_versions = [str(item.version) for item in registry.search_model_versions(f"name='{MODEL_NAME}'")
                         if item.current_stage == "Production" and str(item.version) != version]
    if verify_load:
        if candidate.current_stage != "Staging":
            raise ValueError("Chỉ có thể Promote phiên bản ở Staging")
        active = model_store.production_metadata()
        if active and previous_versions and str(active.get("version")) not in previous_versions:
            raise ValueError("MLflow và MinIO đang khác phiên bản Production. Cần đối soát trước khi promote.")
    metadata = model_store.prepare_production(data, {
        "version": int(version), "tag": candidate.tags.get("version_tag"),
        "arch": run.data.params.get("architecture"),
        "metrics": dict(run.data.metrics),
    })
    if verify_load:
        from app.services.model_service import ModelService

        ModelService(production_metadata=metadata)

    def set_stage(model_version, stage):
        registry.transition_model_version_stage(MODEL_NAME, model_version, stage, archive_existing_versions=False)

    def restore_stages():
        try:
            set_stage(version, candidate.current_stage)
            for previous_version in previous_versions:
                set_stage(previous_version, "Production")
        except Exception as error:
            raise RuntimeError("Khôi phục MLflow thất bại. Cần đối soát Production trước khi thử lại.") from error

    try:
        for previous_version in previous_versions:
            set_stage(previous_version, "Staging")
        set_stage(version, "Production")
    except Exception as error:
        restore_stages()
        raise RuntimeError("Cập nhật MLflow thất bại. Hệ thống giữ phiên bản đang phục vụ.") from error

    try:
        model_store.activate_production(metadata)
    except Exception as error:
        try:
            active = model_store.production_metadata()
        except Exception as check_error:
            raise RuntimeError("Chưa xác định được trạng thái Production. Cần đối soát MLflow và MinIO.") from check_error
        if active and active.get("model_key") == metadata["model_key"]:
            return
        restore_stages()
        raise RuntimeError("Cập nhật MinIO thất bại. Hệ thống giữ phiên bản đang phục vụ.") from error


def get_production(versions=None):
    for item in (list_versions() if versions is None else versions):
        if item["stage"] == "Production":
            return item
    return None
