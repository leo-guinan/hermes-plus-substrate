from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
import json

from .cron_audit import audit_cron
from .config import HermesPlusConfig
from .models import utc_now, write_json


def build_cron_decay_view(
    config: HermesPlusConfig,
    *,
    lookback_days: int = 7,
    audit_path: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Build an inspectable system-level decay view from cron audit receipts.

    This is deliberately read-only. It names where receipt absence is causing decay and
    proposes energy-recycling actions, but it does not pause/remove cron jobs.
    """
    if audit_path and audit_path.exists():
        audit = json.loads(audit_path.read_text())
    else:
        audit_out = (out_dir or config.substrate.root / "views" / "cron_decay") / "source_audit.json"
        audit = audit_cron(config, lookback_days=lookback_days, out=audit_out)

    out_dir = out_dir or config.substrate.root / "views" / "cron_decay"
    out_dir.mkdir(parents=True, exist_ok=True)

    systems = [system_decay(system, audit.get("jobs", [])) for system in audit.get("systems", [])]
    systems.sort(key=lambda s: (s["recycle_priority"], s["missing_runs"], s["decay_score"]), reverse=True)

    totals = {
        "job_count": audit.get("job_count", 0),
        "enabled_jobs": audit.get("enabled_jobs", 0),
        "paused_jobs": audit.get("paused_jobs", 0),
        "expected_runs": audit.get("expected_runs", 0),
        "observed_runs": audit.get("observed_runs", 0),
        "missing_runs": audit.get("missing_runs", 0),
        "receipt_rate": audit.get("cron_rate"),
        "systems_with_zero_receipts": sum(1 for s in systems if s["expected_runs"] and s["observed_runs"] == 0),
        "enabled_zero_receipt_jobs": sum(1 for s in systems for j in s["jobs"] if j["enabled"] and j["expected"] and j["observed"] == 0),
    }
    view = {
        "schema": "hermes-plus-cron-decay-view/v1",
        "generated_at": utc_now(),
        "lookback_days": audit.get("lookback_days", lookback_days),
        "source_audit": str(audit_path) if audit_path else str(out_dir / "source_audit.json"),
        "totals": totals,
        "recycle_queue": build_recycle_queue(systems),
        "systems": systems,
    }

    json_path = out_dir / "cron_decay_view.json"
    html_path = out_dir / "index.html"
    write_json(json_path, view)
    html_path.write_text(render_html(view), encoding="utf-8")
    view["artifacts"] = {"json": str(json_path), "html": str(html_path)}
    write_json(json_path, view)
    return view


def system_decay(system: dict[str, Any], all_jobs: list[dict[str, Any]]) -> dict[str, Any]:
    name = system.get("system", "unknown")
    jobs = [normalize_job(job) for job in all_jobs if job.get("system") == name]
    jobs.sort(key=lambda j: (j["recycle_priority"], j["missing"], j["decay_score"]), reverse=True)
    expected = int(system.get("expected_runs") or 0)
    observed = int(system.get("observed_runs") or 0)
    missing = int(system.get("missing_runs") or 0)
    missing_share = round(missing / expected, 4) if expected else None
    enabled_jobs = int(system.get("enabled_jobs") or 0)
    zero_receipt_enabled = [j for j in jobs if j["enabled"] and j["expected"] and j["observed"] == 0]
    partial_receipt_enabled = [j for j in jobs if j["enabled"] and j["expected"] and 0 < j["observed"] < j["expected"]]
    paused_jobs = [j for j in jobs if not j["enabled"]]
    if enabled_jobs and expected and observed == 0:
        diagnosis = "enabled system with no receipts: either unmaintained or invisible"
        action = "recycle_or_instrument"
        priority = 100 + missing
    elif zero_receipt_enabled:
        diagnosis = "some enabled jobs have no receipts; decay is localized"
        action = "instrument_or_pause_zero_receipt_jobs"
        priority = 70 + sum(j["missing"] for j in zero_receipt_enabled)
    elif partial_receipt_enabled:
        diagnosis = "receipts exist but cadence is leaking"
        action = "tighten_receipt_contracts"
        priority = 40 + sum(j["missing"] for j in partial_receipt_enabled)
    elif enabled_jobs == 0:
        diagnosis = "paused/dead system; recycle unless intentionally archived"
        action = "archive_or_delete_paused_jobs"
        priority = 20 + len(paused_jobs)
    else:
        diagnosis = "receipt evidence currently adequate"
        action = "maintain"
        priority = 0
    return {
        "system": name,
        "maintenance_state": system.get("maintenance_state"),
        "diagnosis": diagnosis,
        "recommended_action": action,
        "recycle_priority": priority,
        "job_count": system.get("job_count", len(jobs)),
        "enabled_jobs": enabled_jobs,
        "paused_jobs": system.get("paused_jobs", len(paused_jobs)),
        "expected_runs": expected,
        "observed_runs": observed,
        "missing_runs": missing,
        "missing_share": missing_share,
        "cron_rate": system.get("cron_rate"),
        "decay_score": system.get("decay_score", 0),
        "zero_receipt_enabled_jobs": len(zero_receipt_enabled),
        "partial_receipt_enabled_jobs": len(partial_receipt_enabled),
        "paused_or_dead_jobs": len(paused_jobs),
        "jobs": jobs,
    }


def normalize_job(job: dict[str, Any]) -> dict[str, Any]:
    expected = int(job.get("expected_runs_lookback", job.get("expected", 0)) or 0)
    observed = int(job.get("observed_runs_lookback", job.get("observed", 0)) or 0)
    missing = int(job.get("missing_runs_lookback", job.get("missing", 0)) or 0)
    enabled = bool(job.get("enabled"))
    state = job.get("maintenance_state") or "unknown"
    if enabled and expected and observed == 0:
        decay_cause = "no_receipts_for_expected_runs"
        recommendation = "pause if unwanted; otherwise add receipt contract before trusting it"
        priority = 100 + missing
    elif enabled and missing > 0:
        decay_cause = "partial_receipt_gap"
        recommendation = "fix cadence, delivery, or durable receipt writing"
        priority = 50 + missing
    elif not enabled:
        decay_cause = "paused_or_dead"
        recommendation = "archive/delete if no owner; document if intentionally dormant"
        priority = 10
    elif state in {"stale", "decaying"}:
        decay_cause = "stale_scheduler_state"
        recommendation = "inspect scheduler state and last_run_at"
        priority = 30
    else:
        decay_cause = "none_detected"
        recommendation = "keep"
        priority = 0
    return {
        "id": job.get("job_id") or job.get("id"),
        "name": job.get("name"),
        "system": job.get("system"),
        "enabled": enabled,
        "state": job.get("state"),
        "maintenance_state": state,
        "schedule_display": job.get("schedule_display"),
        "last_status": job.get("last_status"),
        "last_error": job.get("last_error"),
        "last_delivery_error": job.get("last_delivery_error"),
        "last_run_at": job.get("last_run_at"),
        "last_run_age_hours": job.get("last_run_age_hours"),
        "expected": expected,
        "observed": observed,
        "missing": missing,
        "cron_rate": job.get("cron_rate"),
        "decay_score": job.get("decay_score", 0),
        "decay_cause": decay_cause,
        "recommendation": recommendation,
        "recycle_priority": priority,
        "expected_receipt_path": (job.get("expected_receipt_contract") or {}).get("path"),
        "observed_session_files": job.get("observed_session_files", []),
    }


def build_recycle_queue(systems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    queue: list[dict[str, Any]] = []
    for system in systems:
        for job in system["jobs"]:
            if job["recycle_priority"] <= 0:
                continue
            if job["decay_cause"] == "no_receipts_for_expected_runs":
                action = "decide: pause/recycle or add receipt instrumentation"
            elif job["decay_cause"] == "paused_or_dead":
                action = "decide: remove/archive paused job"
            else:
                action = "repair receipt gap"
            queue.append({
                "system": system["system"],
                "job_id": job["id"],
                "job_name": job["name"],
                "decay_cause": job["decay_cause"],
                "expected": job["expected"],
                "observed": job["observed"],
                "missing": job["missing"],
                "last_run_at": job["last_run_at"],
                "recommended_action": action,
                "priority": job["recycle_priority"],
            })
    queue.sort(key=lambda r: (r["priority"], r["missing"]), reverse=True)
    return queue


def render_html(view: dict[str, Any]) -> str:
    totals = view["totals"]
    system_cards = "\n".join(render_system(system) for system in view["systems"])
    queue_rows = "\n".join(
        f"<tr><td>{escape(str(i+1))}</td><td>{escape(row['system'])}</td><td><code>{escape(str(row['job_id']))}</code><br>{escape(str(row['job_name']))}</td><td>{escape(row['decay_cause'])}</td><td>{row['expected']}/{row['observed']}/{row['missing']}</td><td>{escape(row['recommended_action'])}</td></tr>"
        for i, row in enumerate(view["recycle_queue"][:50])
    )
    return f"""<!doctype html>
<html lang=\"en\">
<head>
<meta charset=\"utf-8\">
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
<title>Hermes+ Cron Decay View</title>
<style>
:root {{ color-scheme: dark; --bg:#0b0d10; --panel:#141922; --muted:#8d97a8; --text:#e8edf5; --bad:#ff6b6b; --warn:#ffd166; --ok:#7bd88f; --line:#263041; --blue:#7aa2f7; }}
body {{ margin:0; font:14px/1.45 ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:var(--bg); color:var(--text); }}
header {{ padding:28px 34px; border-bottom:1px solid var(--line); background:linear-gradient(180deg,#111722,#0b0d10); }}
h1 {{ margin:0 0 8px; font-size:26px; }}
.subtitle {{ color:var(--muted); max-width:900px; }}
.metrics {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; padding:20px 34px; }}
.metric,.card {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; }}
.metric {{ padding:14px; }}
.metric b {{ display:block; font-size:24px; }}
.metric span {{ color:var(--muted); }}
main {{ padding:0 34px 40px; }}
.card {{ margin:16px 0; overflow:hidden; }}
.card summary {{ cursor:pointer; padding:16px 18px; font-weight:700; display:flex; gap:12px; align-items:center; }}
.badge {{ border-radius:999px; padding:2px 8px; font-size:12px; background:#252d3d; color:var(--muted); }}
.decaying {{ color:var(--bad); }} .degraded,.stale {{ color:var(--warn); }} .maintained {{ color:var(--ok); }}
.details {{ padding:0 18px 18px; color:var(--muted); }}
table {{ width:100%; border-collapse:collapse; margin-top:10px; }}
th,td {{ text-align:left; border-top:1px solid var(--line); padding:8px; vertical-align:top; }}
th {{ color:#b8c2d6; font-weight:600; }}
code {{ color:var(--blue); }}
.small {{ font-size:12px; color:var(--muted); }}
.queue {{ padding:18px; }}
</style>
</head>
<body>
<header>
<h1>Hermes+ Cron Decay View</h1>
<div class=\"subtitle\">Read-only attachment view. It shows which systems are decaying because expected cron fires lack durable receipts. It recommends recycle/instrument decisions; it does not pause or remove jobs.</div>
</header>
<section class=\"metrics\">
<div class=\"metric\"><b>{totals['job_count']}</b><span>jobs</span></div>
<div class=\"metric\"><b>{totals['enabled_jobs']}</b><span>enabled</span></div>
<div class=\"metric\"><b>{totals['paused_jobs']}</b><span>paused</span></div>
<div class=\"metric\"><b>{totals['expected_runs']}</b><span>expected fires</span></div>
<div class=\"metric\"><b>{totals['observed_runs']}</b><span>observed receipts</span></div>
<div class=\"metric\"><b>{totals['missing_runs']}</b><span>missing receipts</span></div>
<div class=\"metric\"><b>{totals['receipt_rate']}</b><span>receipt rate</span></div>
<div class=\"metric\"><b>{totals['systems_with_zero_receipts']}</b><span>zero-receipt systems</span></div>
</section>
<main>
<section class=\"card queue\">
<h2>Recycle queue</h2>
<p class=\"small\">Top candidates for energy recycling or receipt instrumentation. Decision still belongs to the operator. Good. A dashboard that deletes things by itself is just a small bureaucracy with a knife.</p>
<table><thead><tr><th>#</th><th>System</th><th>Job</th><th>Decay cause</th><th>exp/obs/miss</th><th>Recommended action</th></tr></thead><tbody>{queue_rows}</tbody></table>
</section>
<h2>Systems</h2>
{system_cards}
</main>
</body>
</html>
"""


def render_system(system: dict[str, Any]) -> str:
    cls = escape(str(system["maintenance_state"]))
    jobs = "\n".join(render_job(job) for job in system["jobs"])
    return f"""<details class=\"card\" open>
<summary><span class=\"{cls}\">{escape(system['system'])}</span><span class=\"badge\">{escape(str(system['maintenance_state']))}</span><span class=\"badge\">rate {escape(str(system['cron_rate']))}</span><span class=\"badge\">missing {system['missing_runs']}</span></summary>
<div class=\"details\">
<div>{escape(system['diagnosis'])}</div>
<div>Recommended: <b>{escape(system['recommended_action'])}</b>. Enabled {system['enabled_jobs']}; paused {system['paused_jobs']}; expected/observed/missing {system['expected_runs']}/{system['observed_runs']}/{system['missing_runs']}.</div>
<table><thead><tr><th>Job</th><th>State</th><th>Cause</th><th>exp/obs/miss</th><th>Last run</th><th>Receipt contract</th><th>Recommendation</th></tr></thead><tbody>{jobs}</tbody></table>
</div>
</details>"""


def render_job(job: dict[str, Any]) -> str:
    name = escape(str(job["name"]))
    jid = escape(str(job["id"]))
    contract = escape(str(job.get("expected_receipt_path") or ""))
    err = ""
    if job.get("last_error") or job.get("last_delivery_error"):
        err = f"<div class=\"small decaying\">{escape(str(job.get('last_error') or job.get('last_delivery_error')))}</div>"
    return f"""<tr>
<td>{name}<br><code>{jid}</code>{err}</td>
<td>{'enabled' if job['enabled'] else 'paused'}<br><span class=\"small\">{escape(str(job['maintenance_state']))}</span></td>
<td>{escape(job['decay_cause'])}</td>
<td>{job['expected']}/{job['observed']}/{job['missing']}</td>
<td>{escape(str(job.get('last_run_at')))}<br><span class=\"small\">age_h {escape(str(job.get('last_run_age_hours')))}</span></td>
<td><code>{contract}</code></td>
<td>{escape(job['recommendation'])}</td>
</tr>"""
