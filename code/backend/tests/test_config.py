from app.repositories.config_repository import DEFAULT_RETRAIN_CONFIG


def test_config_has_core_keys():
    cfg = DEFAULT_RETRAIN_CONFIG
    assert cfg["mode"] in ("artifact", "smoke")
    assert "auto_trigger_enabled" in cfg
    for key in (
        "min_reviewed_images",
        "drift_rate_threshold",
        "low_confidence_rate_threshold",
        "perf_min_accuracy",
        "schedule_cron",
        "cooldown_minutes",
    ):
        assert key in cfg["trigger"], key


def test_smoke_block_present():
    smoke = DEFAULT_RETRAIN_CONFIG["smoke"]
    assert smoke["arch"] == "dermalitenet"
    assert smoke["comparison_mode"] == "single"
    for key in (
        "epochs", "batch_size", "learning_rate", "freeze_backbone", "val_fraction",
        "warm_start_production", "benchmark_warmup", "benchmark_runs",
    ):
        assert key in smoke, key


def test_promote_rules_cover_key_metrics():
    metrics = {rule["metric"] for rule in DEFAULT_RETRAIN_CONFIG["promote_rules"]}
    assert {"macro_f1", "melanoma_recall", "accuracy"} <= metrics


def test_configuration_rejects_impossible_sample_window_and_invalid_model():
    from copy import deepcopy

    import pytest
    from app.repositories.config_repository import DEFAULT_RETRAIN_CONFIG, validate_retrain_config

    config = deepcopy(DEFAULT_RETRAIN_CONFIG)
    validate_retrain_config(config)
    config["trigger"]["min_samples"] = config["trigger"]["auto_window"] + 1
    with pytest.raises(ValueError, match="cửa sổ"):
        validate_retrain_config(config)
    config = deepcopy(DEFAULT_RETRAIN_CONFIG)
    config["smoke"]["archs"] = [{}]
    with pytest.raises(ValueError, match="kiến trúc"):
        validate_retrain_config(config)
