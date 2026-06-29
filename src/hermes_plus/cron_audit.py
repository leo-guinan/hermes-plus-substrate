from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import json
import re

from .config import HermesPlusConfig
from .models import stable_hash, utc_now, write_json

CRON_SESSION_RE = re.compile(r"session_cron_([a-f0-9]+)_(\d{8})_(\d{6})\.json$")
REQUEST_DUMP_CRON_RE = re.compile(r"request_dump_cron_([a-f0-9]+)_(\d{8})_(\d{6})_(\d{8})_(\d{6})_\d+\.json$")

SYSTEM_RULES: list[tuple[str, list[str]]] = [
    ("linkedin", ["linkedin"]),
    ("social_media", ["farcaster", "marvin-x", "x-reply", "x-post", "x-check", "owocki", "cast", "engagement"]),
    ("token_monitoring", ["hunter", "whitemirror", "token", "wallet", "resonance-vps-alert"]),
    ("arc_agi", ["arc-agi", "arc agi", "arc_agi", "wa30", "tr87", "ls20", "g50t", "vc33"]),
    ("youtube_media", ["youtube", "shorts", "video", "media", "transcript", "lancaster business research"]),
    ("universe_substrate", ["universe", "substrate", "sun", "planet", "solar", "bodega", "clock"]),
    ("analytics", ["analytics", "fathom", "conversion"]),
    ("outreach_intake", ["intake", "heartbeat", "email", "lead", "outreach", "admin note inbox"]),
    ("deployment_ops", ["deploy", "vps", "cloudflare", "worker", "pages", "site", "shared-context", "rabbit-hole", "aiforlancaster-daily-guide", "psyop"]),
    ("kaggle", ["kaggle", "leaderboard", "submission"]),
    ("finance", ["bank statement", "nightly prediction"]),
]


def audit_cron(config: HermesPlusConfig, *, lookback_days: int = 7, out: Path | None = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    lookback_start = now - timedelta(days=lookback_days)
    jobs_doc = json.loads(config.hermes.cron_jobs.read_text()) if config.hermes.cron_jobs.exists() else {"jobs": []}
    jobs = jobs_doc.get("jobs", jobs_doc if isinstance(jobs_doc, list) else [])
    cron_sessions = index_cron_sessions(config.hermes.sessions)
    receipts = []
    system_rollup: dict[str, dict[str, Any]] = {}

    for job in jobs:
        receipt = job_receipt(job, cron_sessions.get(job.get("id", ""), []), lookback_start, now)
        receipts.append(receipt)
        sys = receipt["system"]
        bucket = system_rollup.setdefault(sys, {
            "system": sys,
            "job_count": 0,
            "enabled_jobs": 0,
            "paused_jobs": 0,
            "expected_runs": 0,
            "observed_runs": 0,
            "missing_runs": 0,
            "ok_jobs": 0,
            "failing_jobs": 0,
            "stale_jobs": 0,
            "decay_score": 0.0,
            "jobs": [],
        })
        bucket["job_count"] += 1
        if receipt["enabled"]:
            bucket["enabled_jobs"] += 1
        else:
            bucket["paused_jobs"] += 1
        bucket["expected_runs"] += receipt["expected_runs_lookback"]
        bucket["observed_runs"] += receipt["observed_runs_lookback"]
        bucket["missing_runs"] += receipt["missing_runs_lookback"]
        bucket["ok_jobs"] += 1 if receipt["last_status"] == "ok" else 0
        bucket["failing_jobs"] += 1 if receipt["last_status"] not in ("ok", None) else 0
        bucket["stale_jobs"] += 1 if receipt["maintenance_state"] in {"stale", "decaying", "dead_or_paused"} else 0
        bucket["decay_score"] += receipt["decay_score"]
        bucket["jobs"].append({
            "id": receipt["job_id"],
            "name": receipt["name"],
            "enabled": receipt["enabled"],
            "maintenance_state": receipt["maintenance_state"],
            "cron_rate": receipt["cron_rate"],
            "last_run_at": receipt["last_run_at"],
            "expected": receipt["expected_runs_lookback"],
            "observed": receipt["observed_runs_lookback"],
            "missing": receipt["missing_runs_lookback"],
        })

    for bucket in system_rollup.values():
        expected = bucket["expected_runs"]
        bucket["cron_rate"] = round(bucket["observed_runs"] / expected, 4) if expected else None
        bucket["decay_score"] = round(bucket["decay_score"], 4)
        bucket["maintenance_state"] = classify_system(bucket)

    audit = {
        "schema": "hermes-plus-cron-audit/v1",
        "generated_at": utc_now(),
        "lookback_days": lookback_days,
        "cron_jobs_path": str(config.hermes.cron_jobs),
        "sessions_path": str(config.hermes.sessions),
        "job_count": len(receipts),
        "enabled_jobs": sum(1 for r in receipts if r["enabled"]),
        "paused_jobs": sum(1 for r in receipts if not r["enabled"]),
        "expected_runs": sum(r["expected_runs_lookback"] for r in receipts),
        "observed_runs": sum(r["observed_runs_lookback"] for r in receipts),
        "missing_runs": sum(r["missing_runs_lookback"] for r in receipts),
        "cron_rate": None,
        "jobs": sorted(receipts, key=lambda r: (r["system"], r["name"])),
        "systems": sorted(system_rollup.values(), key=lambda r: (r["maintenance_state"] != "decaying", -r["decay_score"], r["system"])),
    }
    audit["cron_rate"] = round(audit["observed_runs"] / audit["expected_runs"], 4) if audit["expected_runs"] else None
    if out is None:
        out = config.substrate.root / "receipts" / "cron_audit.json"
    write_json(out, audit)
    jsonl = out.with_suffix(".jsonl")
    with jsonl.open("w", encoding="utf-8") as fh:
        for receipt in audit["jobs"]:
            fh.write(json.dumps(receipt, sort_keys=True) + "\n")
    return audit


def job_receipt(job: dict[str, Any], sessions: list[dict[str, Any]], lookback_start: datetime, now: datetime) -> dict[str, Any]:
    job_id = job.get("id") or job.get("job_id") or "unknown"
    name = job.get("name") or job_id
    enabled = bool(job.get("enabled")) and job.get("state") != "paused"
    schedule = job.get("schedule") or {}
    expected_times = expected_fire_times(job, lookback_start, now) if enabled else []
    observed = [s for s in sessions if lookback_start <= s["started_at_dt"] <= now]
    last_run_at = parse_dt(job.get("last_run_at"))
    age_hours = round((now - last_run_at).total_seconds() / 3600, 2) if last_run_at else None
    expected = len(expected_times)
    observed_count = len(observed)
    missing = max(0, expected - observed_count)
    cron_rate = round(observed_count / expected, 4) if expected else None
    decay_score = compute_decay_score(enabled, age_hours, expected, missing, job)
    maintenance_state = classify_job(enabled, age_hours, expected, missing, job)
    system = infer_system(job)
    receipt = {
        "schema": "hermes-plus-cron-job-receipt/v1",
        "receipt_id": f"cron_receipt_{stable_hash({'job_id': job_id, 'generated': utc_now()})[:16]}",
        "job_id": job_id,
        "name": name,
        "system": system,
        "enabled": enabled,
        "state": job.get("state"),
        "schedule": schedule,
        "schedule_display": job.get("schedule_display") or schedule.get("display"),
        "last_status": job.get("last_status"),
        "last_error": job.get("last_error"),
        "last_delivery_error": job.get("last_delivery_error"),
        "created_at": job.get("created_at"),
        "last_run_at": job.get("last_run_at"),
        "next_run_at": job.get("next_run_at"),
        "last_run_age_hours": age_hours,
        "repeat_completed": (job.get("repeat") or {}).get("completed"),
        "expected_runs_lookback": expected,
        "observed_runs_lookback": observed_count,
        "missing_runs_lookback": missing,
        "cron_rate": cron_rate,
        "observed_session_files": [s["path"] for s in observed[-10:]],
        "expected_receipt_contract": {
            "path": f"receipts/cron/{job_id}/YYYY-MM-DDTHHMMSSZ.json",
            "schema": "hermes-plus-cron-job-receipt/v1",
            "freshness_sla_seconds": schedule_to_sla_seconds(schedule),
        },
        "maintenance_state": maintenance_state,
        "decay_score": decay_score,
    }
    return receipt


def index_cron_sessions(sessions_dir: Path) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not sessions_dir.exists():
        return result
    for path in sessions_dir.glob("session_cron_*.json"):
        m = CRON_SESSION_RE.match(path.name)
        if not m:
            continue
        job_id, date_s, time_s = m.groups()
        dt = datetime.strptime(date_s + time_s, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        result[job_id].append({"path": str(path), "started_at": dt.isoformat().replace("+00:00", "Z"), "started_at_dt": dt, "kind": "session"})
    for path in sessions_dir.glob("request_dump_cron_*.json"):
        m = REQUEST_DUMP_CRON_RE.match(path.name)
        if not m:
            continue
        job_id, start_date, start_time, _end_date, _end_time = m.groups()
        dt = datetime.strptime(start_date + start_time, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        result[job_id].append({"path": str(path), "started_at": dt.isoformat().replace("+00:00", "Z"), "started_at_dt": dt, "kind": "request_dump"})
    for rows in result.values():
        rows.sort(key=lambda r: r["started_at_dt"])
    return result


def expected_fire_times(job: dict[str, Any], start: datetime, end: datetime) -> list[datetime]:
    schedule = job.get("schedule") or {}
    kind = schedule.get("kind")
    if kind == "interval":
        minutes = int(schedule.get("minutes") or 0)
        if minutes <= 0:
            return []
        anchor = parse_dt(job.get("last_run_at")) or parse_dt(job.get("created_at")) or start
        # Walk backward from anchor to first tick after start, then forward. Good enough for receipts.
        tick = anchor
        while tick > start:
            tick -= timedelta(minutes=minutes)
        while tick < start:
            tick += timedelta(minutes=minutes)
        out = []
        while tick <= end:
            out.append(tick)
            tick += timedelta(minutes=minutes)
        return out
    if kind == "cron":
        expr = schedule.get("expr") or ""
        return expected_cron_expr(expr, start, end)
    return []


def expected_cron_expr(expr: str, start: datetime, end: datetime) -> list[datetime]:
    parts = expr.split()
    if len(parts) != 5:
        return []
    minute_s, hour_s, dom_s, month_s, dow_s = parts
    # minute-resolution scan is acceptable for 7-30 day audit and dependency-free.
    out = []
    cur = start.replace(second=0, microsecond=0)
    if cur < start:
        cur += timedelta(minutes=1)
    while cur <= end:
        if matches_field(cur.minute, minute_s, 0, 59) and matches_field(cur.hour, hour_s, 0, 23) and matches_field(cur.day, dom_s, 1, 31) and matches_field(cur.month, month_s, 1, 12) and matches_dow(cur, dow_s):
            out.append(cur)
        cur += timedelta(minutes=1)
    return out


def matches_dow(dt: datetime, field: str) -> bool:
    if field == "*":
        return True
    cron_dow = (dt.weekday() + 1) % 7  # Python Mon=0, cron Sun=0
    return matches_field(cron_dow, field, 0, 7) or (cron_dow == 0 and field == "7")


def matches_field(value: int, field: str, min_v: int, max_v: int) -> bool:
    if field == "*":
        return True
    for part in field.split(","):
        if part.startswith("*/"):
            step = int(part[2:])
            if (value - min_v) % step == 0:
                return True
        elif "-" in part:
            a, b = [int(x) for x in part.split("-", 1)]
            if a <= value <= b:
                return True
        else:
            try:
                if value == int(part):
                    return True
            except ValueError:
                pass
    return False


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def infer_system(job: dict[str, Any]) -> str:
    haystack = " ".join(str(job.get(k) or "") for k in ["name", "prompt", "script", "skill", "skills"]).lower()
    best = ("misc", 0)
    for system, terms in SYSTEM_RULES:
        score = sum(1 for term in terms if term in haystack)
        if score > best[1]:
            best = (system, score)
    return best[0]


def compute_decay_score(enabled: bool, age_hours: float | None, expected: int, missing: int, job: dict[str, Any]) -> float:
    score = 0.0
    if not enabled:
        score += 5.0
    if age_hours is None:
        score += 3.0
    elif age_hours > 24 * 30:
        score += 4.0
    elif age_hours > 24 * 7:
        score += 2.0
    elif age_hours > 24:
        score += 1.0
    if expected:
        score += 5.0 * (missing / expected)
    if job.get("last_status") not in ("ok", None):
        score += 2.0
    return round(score, 4)


def classify_job(enabled: bool, age_hours: float | None, expected: int, missing: int, job: dict[str, Any]) -> str:
    if not enabled:
        return "dead_or_paused"
    if expected and missing == expected:
        return "decaying"
    if age_hours is None or age_hours > 24 * 7:
        return "stale"
    if missing > 0:
        return "degraded"
    return "maintained"


def classify_system(bucket: dict[str, Any]) -> str:
    if bucket["enabled_jobs"] == 0:
        return "dead_or_paused"
    if bucket["expected_runs"] and bucket["observed_runs"] == 0:
        return "decaying"
    if bucket["missing_runs"] > 0:
        return "degraded"
    if bucket["stale_jobs"]:
        return "stale"
    return "maintained"


def schedule_to_sla_seconds(schedule: dict[str, Any]) -> int | None:
    if schedule.get("kind") == "interval" and schedule.get("minutes"):
        return int(schedule["minutes"]) * 60 * 2
    if schedule.get("kind") == "cron":
        return 36 * 3600
    return None
