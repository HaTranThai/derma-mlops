import re

from psycopg.types.json import Jsonb

from app.db.database import pool

RETRAIN_CONFIG_KEY = "retrain_config"

DEFAULT_RETRAIN_CONFIG = {
    "mode": "artifact",
    "auto_trigger_enabled": False,
    "trigger": {
        "min_reviewed_images": 100,
        "low_confidence_rate_threshold": 0.30,
        "drift_rate_threshold": 0.30,
        "min_samples": 10,
        "auto_window": 50,
        "perf_min_accuracy": 0.70,
        "perf_min_reviews": 20,
        "perf_window": 100,
        "schedule_cron": "0 2 1 * *",
        "auto_check_interval_seconds": 30,
        "cooldown_minutes": 2,
    },
    "smoke": {
        "comparison_mode": "single",
        "arch": "dermalitenet",
        "archs": None,
        "subset_per_class": None,
        "epochs": 3,
        "batch_size": 16,
        "learning_rate": 0.001,
        "freeze_backbone": True,
        "warm_start_production": False,
        "val_fraction": 0.3,
        "seed": 42,
        "benchmark_warmup": 5,
        "benchmark_runs": 30,
        "version_tag": "smoke",
    },
    "promote_rules": [
        {"metric": "macro_f1", "rule": "not_worse", "margin": 0.005},
        {"metric": "melanoma_recall", "rule": "not_worse"},
        {"metric": "melanoma_recall", "rule": "min", "min": 0.40},
        {"metric": "accuracy", "rule": "tolerance", "max_drop": 0.02},
    ],
}


def _number(data, key, minimum, maximum, *, integer=False):
    value = data.get(key)
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(f"{key} phải nằm trong khoảng {minimum} đến {maximum}")
    if integer and type(value) is not int:
        raise ValueError(f"{key} phải là số nguyên")


def validate_retrain_config(config):
    trigger, smoke, rules = (config.get(key) for key in ("trigger", "smoke", "promote_rules"))
    if config.get("mode") not in ("smoke", "artifact") or type(config.get("auto_trigger_enabled")) is not bool:
        raise ValueError("Chế độ retrain hoặc auto-trigger không hợp lệ")
    if not isinstance(trigger, dict) or not isinstance(smoke, dict) or not isinstance(rules, list) or not rules:
        raise ValueError("Cần đủ cấu hình trigger, smoke và quy tắc gate")
    for key in ("min_reviewed_images", "min_samples", "auto_window", "perf_min_reviews",
                "perf_window", "auto_check_interval_seconds"):
        _number(trigger, key, 1, 1_000_000, integer=True)
    for key in ("drift_rate_threshold", "low_confidence_rate_threshold", "perf_min_accuracy"):
        _number(trigger, key, 0, 1)
    _number(trigger, "cooldown_minutes", 0, 1_000_000)
    if trigger["min_samples"] > trigger["auto_window"] or trigger["perf_min_reviews"] > trigger["perf_window"]:
        raise ValueError("Số mẫu tối thiểu vượt quá kích thước cửa sổ")
    cron = trigger.get("schedule_cron")
    if not isinstance(cron, str) or len(cron.split()) != 5:
        raise ValueError("Lịch cron cần đủ 5 trường")
    supported = {"dermalitenet", "mobilenet_v3_small", "shufflenet_v2_x0_5", "squeezenet1_1"}
    selected = smoke.get("archs")
    comparison = smoke.get("comparison_mode")
    if (comparison not in ("single", "selected", "all") or not isinstance(smoke.get("arch"), str) or smoke["arch"] not in supported
            or (selected is not None and (not isinstance(selected, list) or any(not isinstance(x, str) or x not in supported for x in selected)))):
        raise ValueError("Chế độ so sánh hoặc kiến trúc retrain không hợp lệ")
    for key in ("epochs", "batch_size", "benchmark_runs"):
        _number(smoke, key, 1, 100_000, integer=True)
    _number(smoke, "seed", 0, 2**32 - 1, integer=True)
    _number(smoke, "benchmark_warmup", 0, 100_000, integer=True)
    if smoke.get("subset_per_class") is not None:
        _number(smoke, "subset_per_class", 1, 1_000_000, integer=True)
    _number(smoke, "learning_rate", 1e-12, 1)
    _number(smoke, "val_fraction", 1e-6, 1 - 1e-6)
    if any(type(smoke.get(key)) is not bool for key in ("freeze_backbone", "warm_start_production")):
        raise ValueError("Tuỳ chọn freeze hoặc warm-start không hợp lệ")
    version = smoke.get("version_tag")
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,48}", version):
        raise ValueError("Tag phiên bản dùng tối đa 48 ký tự chữ, số, dấu chấm, gạch dưới hoặc gạch nối")
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("metric") not in ("macro_f1", "melanoma_recall", "accuracy"):
            raise ValueError("Gate có metric không hợp lệ")
        kind = rule.get("rule")
        if kind == "min":
            _number(rule, "min", 0, 1)
        elif kind == "tolerance":
            _number(rule, "max_drop", 0, 1)
        elif kind == "not_worse":
            _number({"margin": rule.get("margin", 0)}, "margin", 0, 1)
        else:
            raise ValueError("Gate có quy tắc không hợp lệ")


def get_config(key=RETRAIN_CONFIG_KEY):
    with pool.connection() as conn:
        row = conn.execute("SELECT value FROM system_config WHERE key = %s", (key,)).fetchone()
    default = DEFAULT_RETRAIN_CONFIG
    if row is None or not isinstance(row["value"], dict):
        return default
    stored = row["value"]
    return {
        **default,
        **stored,
        **{field: {**default[field], **(stored[field] if isinstance(stored.get(field), dict) else {})}
           for field in ("smoke", "trigger")},
    }


def set_config(value, key=RETRAIN_CONFIG_KEY, updated_by="admin"):
    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO system_config (key, value, updated_by)
            VALUES (%s, %s, %s)
            ON CONFLICT (key) DO UPDATE
            SET value = EXCLUDED.value, updated_at = now(), updated_by = EXCLUDED.updated_by
            """,
            (key, Jsonb(value), updated_by),
        )
    return value


def get_value(key, default=None):
    with pool.connection() as conn:
        row = conn.execute("SELECT value FROM system_config WHERE key = %s", (key,)).fetchone()
    return row["value"] if row else default


LAST_TRAINED_KEY = "last_trained_data_version"


def get_last_trained_data_version():
    value = get_value(LAST_TRAINED_KEY)
    return value.get("dv") if isinstance(value, dict) else None


def set_last_trained_data_version(dv):
    set_config({"dv": dv}, key=LAST_TRAINED_KEY)
