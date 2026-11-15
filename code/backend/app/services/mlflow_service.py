import json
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

SEED_MODELS = [
    {
        "version_tag": "v1",
        "metrics": {"macro_f1": 0.4066, "melanoma_recall": 0.4301, "accuracy": 0.7410},
        "stage": "Production",
    },
    {
        "version_tag": "v2",
        "metrics": {"macro_f1": 0.7145, "melanoma_recall": 0.5806, "accuracy": 0.8410},
        "stage": "Staging",
    },
]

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


def _log_artifact(version_tag, metrics):
    if version_tag == "v2" and os.path.exists(settings.MODEL_PATH):
        mlflow.log_artifact(settings.MODEL_PATH, artifact_path="model")
        return
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "metrics.json")
        with open(path, "w") as handle:
            json.dump(metrics, handle)
        mlflow.log_artifact(path, artifact_path="model")


def _seed_one(client, spec):
    mlflow.set_experiment(settings.MLFLOW_EXPERIMENT)
    with mlflow.start_run(run_name=f"seed_{spec['version_tag']}") as run:
        mlflow.log_params({"architecture": "dermalitenet", "version": spec["version_tag"], "image_size": 224})
        mlflow.log_metrics(spec["metrics"])
        _log_artifact(spec["version_tag"], spec["metrics"])
        run_id = run.info.run_id
    version = client.create_model_version(
        name=MODEL_NAME,
        source=f"runs:/{run_id}/model",
        run_id=run_id,
        tags={"version_tag": spec["version_tag"]},
    )
    client.transition_model_version_stage(MODEL_NAME, version.version, spec["stage"])
    return {"version": version.version, "tag": spec["version_tag"], "stage": spec["stage"]}


def seed_models():
    client = _client()
    _ensure_registered_model(client)
    existing = {mv.tags.get("version_tag"): mv for mv in client.search_model_versions(f"name='{MODEL_NAME}'")}
    result = []
    for spec in SEED_MODELS:
        tag = spec["version_tag"]
        if tag in existing:
            version = existing[tag].version
            client.transition_model_version_stage(MODEL_NAME, version, spec["stage"])
            result.append({"version": int(version), "tag": tag, "stage": spec["stage"], "created": False})
        else:
            result.append({**_seed_one(client, spec), "created": True})
    return result


def _version_checkpoint_bytes(version):
    client = _client()
    mv = client.get_model_version(MODEL_NAME, str(version))
    local_dir = mlflow.artifacts.download_artifacts(run_id=mv.run_id, artifact_path="model")
    pt_name = next(f for f in os.listdir(local_dir) if f.endswith(".pt"))
    with open(os.path.join(local_dir, pt_name), "rb") as handle:
        data = handle.read()
    run = client.get_run(mv.run_id)
    return data, mv, run


def _sync_production_to_store(version):
    from app.services import model_store

    data, mv, run = _version_checkpoint_bytes(version)
    meta = {
        "version": int(version),
        "tag": mv.tags.get("version_tag"),
        "arch": run.data.params.get("architecture"),
        "metrics": {k: round(float(v), 4) for k, v in run.data.metrics.items()},
    }
    model_store.set_production(data, meta)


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


def get_candidate():
    for item in reversed(list_versions()):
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


def evaluate_gate(production_metrics, candidate_metrics, rules=None):
    rules = rules or PROMOTE_RULES
    checks = []
    passed = True
    for rule in rules:
        metric = rule["metric"]
        rtype = rule["rule"]
        cand = float(candidate_metrics.get(metric, 0.0))
        if rtype == "min":
            floor = float(rule.get("min", 0.0))
            ok = cand >= floor
            checks.append({"metric": metric, "rule": "min", "floor": floor, "candidate": cand, "passed": ok})
        else:
            prod = float(production_metrics.get(metric, 0.0))
            if rtype == "tolerance":
                ok = cand >= prod - rule.get("max_drop", 0.0)
            else:
                ok = cand >= prod - 1e-9 + rule.get("margin", 0.0)
            checks.append({"metric": metric, "production": prod, "candidate": cand, "rule": rtype,
                           "margin": rule.get("margin", 0.0), "passed": ok})
        passed = passed and ok
    return {"passed": passed, "checks": checks}


def promote_version(version):
    client = _client()
    client.transition_model_version_stage(
        MODEL_NAME, str(version), "Production", archive_existing_versions=True
    )
    try:
        _sync_production_to_store(version)
    except Exception as err:
        logger.warning("Sync production -> models bucket loi: %s", err)
        raise RuntimeError(f"Không đồng bộ được model Production vào MinIO: {err}") from err


def get_production():
    for item in list_versions():
        if item["stage"] == "Production":
            return item
    return None
