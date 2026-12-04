import asyncio
import logging
from datetime import datetime, timezone

from app.repositories import config_repository, monitoring_repository, review_repository, run_repository
from app.services import ingest_service, retrain_service

logger = logging.getLogger("auto_trigger")

STATE_KEY = "auto_trigger_state"


def _last_retrain_time(state):
    dispatched_at = state.get("dispatched_at")
    last_dispatch = datetime.fromisoformat(dispatched_at) if dispatched_at else None
    candidates = [t for t in [run_repository.last_triggered_at(), last_dispatch] if t is not None]
    return max(candidates) if candidates else None


def _cooldown_ok(trig, last_retrain):
    if last_retrain is None:
        return True
    elapsed_min = (datetime.now(timezone.utc) - last_retrain).total_seconds() / 60.0
    return elapsed_min >= trig.get("cooldown_minutes", 2)


def _signal_reviewed_data(trig):
    threshold = trig.get("min_reviewed_images", 100)
    count = review_repository.count_uningested_reviews()
    return count >= threshold, {"uningested_reviews": count, "threshold": threshold}


def _signal_drift(trig):
    stats = monitoring_repository.summary(trig.get("auto_window", 50))
    min_samples = trig.get("min_samples", 10)
    drift_thr = trig.get("drift_rate_threshold", 0.30)
    low_thr = trig.get("low_confidence_rate_threshold", 0.30)
    if stats["total"] < min_samples:
        return False, {"total": stats["total"], "min_samples": min_samples, "note": "not_enough_samples"}
    fired = stats["drift_rate"] > drift_thr or stats["low_confidence_rate"] > low_thr
    return fired, {
        "drift_rate": round(stats["drift_rate"], 3),
        "low_confidence_rate": round(stats["low_confidence_rate"], 3),
        "drift_threshold": drift_thr,
        "low_confidence_threshold": low_thr,
    }


def _signal_performance(trig):
    min_reviews = trig.get("perf_min_reviews", 20)
    min_acc = trig.get("perf_min_accuracy", 0.70)
    perf = review_repository.online_accuracy(trig.get("perf_window", 100))
    if perf["count"] < min_reviews:
        return False, {"reviewed": perf["count"], "min_reviews": min_reviews, "note": "not_enough_reviews"}
    return perf["accuracy"] < min_acc, {
        "online_accuracy": round(perf["accuracy"], 3),
        "min_accuracy": min_acc,
        "reviewed": perf["count"],
    }


def _assess(trig):
    signals = {
        "S1": _signal_reviewed_data(trig),
        "S2": _signal_drift(trig),
        "S3": _signal_performance(trig),
    }
    checks = {}
    fired = []
    for code, (ok, detail) in signals.items():
        checks[code] = {"fired": ok, **detail}
        if ok:
            fired.append(code)
    return fired, checks


def _decision(config, state):
    trig = config.get("trigger", {})
    fired, checks = _assess(trig)
    # Carry over the last automatic attempt during the first upgrade.
    latched = state.get("signals", []) if state is not None else run_repository.last_auto_trigger_reason().split("+")
    waiting_for_reset = [code for code in fired if code in latched]
    ready = [code for code in fired if code not in waiting_for_reset]
    cooldown_ok = _cooldown_ok(trig, _last_retrain_time(state or {}))
    enabled = bool(config.get("auto_trigger_enabled"))
    return {
        "enabled": enabled,
        "fired": fired,
        "ready": ready,
        "waiting_for_reset": waiting_for_reset,
        "cooldown_ok": cooldown_ok,
        "would_trigger": enabled and bool(ready) and cooldown_ok,
        "checks": checks,
    }


def status():
    return _decision(config_repository.get_config(), config_repository.get_value(STATE_KEY))


def evaluate():
    config = config_repository.get_config()
    if not config.get("auto_trigger_enabled"):
        return [], {"enabled": False}
    with ingest_service.workspace_lease() as locked:
        if not locked:
            return [], {"enabled": True, "note": "busy"}
        state = config_repository.get_value(STATE_KEY)
        decision = _decision(config_repository.get_config(), state)
        to_dispatch = decision["ready"] if decision["would_trigger"] else []
        next_state = {
            "signals": sorted(decision["waiting_for_reset"] + to_dispatch),
            "dispatched_at": (state or {}).get("dispatched_at"),
        }
        if to_dispatch:
            # Persist the claim before sending to Prefect in case its response is lost.
            next_state["dispatched_at"] = datetime.now(timezone.utc).isoformat()
        if next_state != state:
            config_repository.set_config(next_state, key=STATE_KEY, updated_by="auto_trigger")
        return to_dispatch, decision


def _interval():
    return config_repository.get_config().get("trigger", {}).get("auto_check_interval_seconds", 30)


async def loop():
    logger.info("Auto-trigger loop khoi dong (S1-S3; S4 do Prefect cron).")
    while True:
        try:
            fired, detail = await asyncio.to_thread(evaluate)
            if fired:
                reason = "+".join(fired)
                logger.warning("Auto-trigger retrain: %s | %s", reason, detail.get("checks"))
                await asyncio.to_thread(retrain_service.trigger, reason)
        except Exception as err:
            logger.warning("auto_trigger loop loi: %s", err)
        interval = await asyncio.to_thread(_interval)
        await asyncio.sleep(interval)
