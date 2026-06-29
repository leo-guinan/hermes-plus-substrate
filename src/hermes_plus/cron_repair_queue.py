from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any
import json
import shlex

from .config import HermesPlusConfig
from .cron_decay_view import build_cron_decay_view
from .models import utc_now, write_json


DEFAULT_ACTIVE_CAUSES = {"partial_receipt_gap", "stale_scheduler_state"}


def build_cron_repair_queue(
    config: HermesPlusConfig,
    *,
    lookback_days: int = 7,
    decay_view_path: Path | None = None,
    out_dir: Path | None = None,
    active_systems: list[str] | None = None,
    active_jobs: list[str] | None = None,
    include_zero_receipt: bool = False,
    limit: int = 25,
) -> dict[str, Any]:
    """Build an active-only queue for repairing cron receipt gaps.

    The queue only includes jobs that are plausibly being actively looked at:
    - jobs/systems explicitly selected by the operator; or
    - enabled jobs with some recent receipt/session evidence but missing expected receipts.

    Dark zero-receipt jobs are excluded by default. They belong in the recycle queue
    unless the operator explicitly selects them.
    """
    out_dir = out_dir or config.substrate.root / "views" / "cron_repair_queue"
    out_dir.mkdir(parents=True, exist_ok=True)

    if decay_view_path and decay_view_path.exists():
        decay_view = json.loads(decay_view_path.read_text())
    else:
        decay_view = build_cron_decay_view(config, lookback_days=lookback_days, out_dir=out_dir / "decay_view")

    active_system_set = {s.strip() for s in (active_systems or []) if s.strip()}
    active_job_set = {j.strip() for j in (active_jobs or []) if j.strip()}
    selected = []
    for system in decay_view.get("systems", []):
        for job in system.get("jobs", []):
            row = repair_candidate(system, job, out_dir=out_dir)
            if not row:
                continue
            is_operator_selected = row["system"] in active_system_set or row["job_id"] in active_job_set
            is_observed_active = row["observed"] > 0 and row["decay_cause"] in DEFAULT_ACTIVE_CAUSES
            is_zero_selected = include_zero_receipt and row["decay_cause"] == "no_receipts_for_expected_runs" and is_operator_selected
            if is_operator_selected or is_observed_active or is_zero_selected:
                if row["decay_cause"] == "no_receipts_for_expected_runs" and not (include_zero_receipt or is_operator_selected):
                    continue
                selected.append(row)

    selected.sort(key=lambda r: (r["priority"], r["missing"], r["expected"]), reverse=True)
    selected = selected[:limit]

    prompts_dir = out_dir / "agent_prompts"
    scripts_dir = out_dir / "agent_scripts"
    commands_dir = out_dir / "agent_commands"
    prompts_dir.mkdir(exist_ok=True)
    scripts_dir.mkdir(exist_ok=True)
    commands_dir.mkdir(exist_ok=True)
    for row in selected:
        prompt_path = prompts_dir / f"repair_{safe_id(row['job_id'])}.md"
        script_path = scripts_dir / f"repair_{safe_id(row['job_id'])}.sh"
        command_path = commands_dir / f"repair_{safe_id(row['job_id'])}.command"
        prompt = agent_prompt(row, config=config)
        prompt_path.write_text(prompt, encoding="utf-8")
        command = f"hermes chat -q {shlex.quote(prompt)}"
        script_body = "#!/usr/bin/env bash\nset -euo pipefail\n" + command + "\n"
        script_path.write_text(script_body, encoding="utf-8")
        command_path.write_text(script_body + "printf '\\nAgent finished. Press Enter to close. '\nread -r _\n", encoding="utf-8")
        script_path.chmod(0o755)
        command_path.chmod(0o755)
        row["agent_prompt_path"] = str(prompt_path)
        row["agent_script_path"] = str(script_path)
        row["agent_command_path"] = str(command_path)
        row["agent_command"] = command

    queue = {
        "schema": "hermes-plus-cron-repair-queue/v1",
        "generated_at": utc_now(),
        "lookback_days": decay_view.get("lookback_days", lookback_days),
        "selection_policy": {
            "default": "enabled jobs with partial/stale receipt evidence only",
            "active_systems": sorted(active_system_set),
            "active_jobs": sorted(active_job_set),
            "include_zero_receipt_when_selected": include_zero_receipt,
            "excluded_by_default": "zero-receipt dark jobs; recycle or explicitly select before repairing",
        },
        "source_decay_view": str(decay_view_path) if decay_view_path else decay_view.get("artifacts", {}).get("json"),
        "count": len(selected),
        "items": selected,
    }
    json_path = out_dir / "cron_repair_queue.json"
    html_path = out_dir / "index.html"
    write_json(json_path, queue)
    html_path.write_text(render_html(queue), encoding="utf-8")
    queue["artifacts"] = {"json": str(json_path), "html": str(html_path), "prompts_dir": str(prompts_dir), "scripts_dir": str(scripts_dir), "commands_dir": str(commands_dir)}
    write_json(json_path, queue)
    return queue


def repair_candidate(system: dict[str, Any], job: dict[str, Any], *, out_dir: Path) -> dict[str, Any] | None:
    if not job.get("enabled"):
        return None
    expected = int(job.get("expected") or 0)
    observed = int(job.get("observed") or 0)
    missing = int(job.get("missing") or 0)
    if expected <= 0 or missing <= 0:
        return None
    cause = job.get("decay_cause") or "unknown"
    if cause == "no_receipts_for_expected_runs":
        priority = 10 + missing  # deliberately below partial evidence unless explicitly selected
        fix_type = "instrument_dark_job_only_if_operator_selected"
    elif cause == "partial_receipt_gap":
        priority = 1000 + missing
        fix_type = "repair_existing_receipt_path"
    elif cause == "stale_scheduler_state":
        priority = 500 + missing
        fix_type = "inspect_stale_scheduler_state"
    else:
        return None
    return {
        "system": system.get("system"),
        "job_id": job.get("id"),
        "job_name": job.get("name"),
        "decay_cause": cause,
        "fix_type": fix_type,
        "priority": priority,
        "expected": expected,
        "observed": observed,
        "missing": missing,
        "cron_rate": job.get("cron_rate"),
        "last_run_at": job.get("last_run_at"),
        "last_run_age_hours": job.get("last_run_age_hours"),
        "expected_receipt_path": job.get("expected_receipt_path"),
        "observed_session_files": job.get("observed_session_files", []),
        "system_action": system.get("recommended_action"),
        "operator_warning": "repair because this job has live evidence" if observed else "dark job: repair only if operator actively selected it",
    }


def agent_prompt(row: dict[str, Any], *, config: HermesPlusConfig) -> str:
    observed_files = "\n".join(f"- {p}" for p in row.get("observed_session_files", [])[:10]) or "- none indexed"
    return f"""You are a Hermes Agent repair worker. Fix missing durable receipts for one cron job only.

Repository: /Users/leoguinan/Projects/hermes-plus-substrate
Hermes cron jobs file: {config.hermes.cron_jobs}
Hermes sessions dir: {config.hermes.sessions}

Target job:
- id: {row['job_id']}
- name: {row['job_name']}
- system: {row['system']}
- decay cause: {row['decay_cause']}
- expected / observed / missing over lookback: {row['expected']} / {row['observed']} / {row['missing']}
- expected receipt path contract: {row.get('expected_receipt_path')}
- last run: {row.get('last_run_at')}

Observed session/request evidence:
{observed_files}

Task:
1. Inspect the cron job definition and any script/prompt it runs.
2. Determine why durable receipts are missing or incomplete.
3. Add the smallest safe receipt-writing instrumentation possible. Preferred contract: receipts/cron/{row['job_id']}/YYYY-MM-DDTHHMMSSZ.json with job_id, expected_tick_at if knowable, started_at, finished_at, status, output_paths, input cursor/hash if applicable, and error if failed.
4. Do not pause, delete, or rewrite unrelated cron jobs.
5. Run a local verification that exercises the receipt path without external side effects where possible.
6. Return a concise repair receipt: files changed, verification command/result, and any remaining blocker.

If the job depends on private credentials or live external systems, do not fake success. Add a no-op-safe receipt wrapper or state the exact blocker.
"""


def render_html(queue: dict[str, Any]) -> str:
    rows = "\n".join(render_row(i + 1, row) for i, row in enumerate(queue.get("items", [])))
    return f"""<!doctype html>
<html lang=\"en\">
<head>
<meta charset=\"utf-8\">
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
<title>Hermes+ Cron Receipt Repair Queue</title>
<style>
:root {{ color-scheme: dark; --bg:#090b0f; --panel:#141922; --line:#273142; --text:#e8edf5; --muted:#8f9aab; --blue:#7aa2f7; --warn:#ffd166; --bad:#ff6b6b; --ok:#7bd88f; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.45 ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
header {{ padding:28px 34px; border-bottom:1px solid var(--line); background:linear-gradient(180deg,#121927,#090b0f); }}
h1 {{ margin:0 0 8px; font-size:26px; }}
.subtitle {{ color:var(--muted); max-width:980px; }}
main {{ padding:24px 34px 44px; }}
.card {{ background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }}
table {{ width:100%; border-collapse:collapse; }}
th,td {{ text-align:left; vertical-align:top; border-top:1px solid var(--line); padding:10px 8px; }}
th {{ color:#bcc7d8; border-top:0; }}
code {{ color:var(--blue); overflow-wrap:anywhere; }}
.small {{ color:var(--muted); font-size:12px; }}
button {{ background:#22304a; color:var(--text); border:1px solid #3b4d70; padding:7px 10px; border-radius:8px; cursor:pointer; margin:2px 0; }}
button:hover {{ background:#2e4164; }}
.warn {{ color:var(--warn); }} .bad {{ color:var(--bad); }} .ok {{ color:var(--ok); }}
pre {{ white-space:pre-wrap; background:#0c111a; border:1px solid var(--line); padding:10px; border-radius:10px; max-height:160px; overflow:auto; }}
</style>
</head>
<body>
<header>
<h1>Cron Receipt Repair Queue</h1>
<div class=\"subtitle\">Active-only queue: defaults to jobs with some observed evidence but missing receipts. Dark zero-receipt jobs stay out unless explicitly selected. We repair the living; we recycle the ghosts.</div>
</header>
<main>
<section class=\"card\">
<b>{queue.get('count', 0)}</b> repair candidates · generated {escape(str(queue.get('generated_at')))}<br>
<span class=\"small\">Policy: {escape(queue.get('selection_policy', {}).get('default', ''))}. Excluded by default: {escape(queue.get('selection_policy', {}).get('excluded_by_default', ''))}.</span>
</section>
<section class=\"card\">
<table><thead><tr><th>#</th><th>Job</th><th>Why active</th><th>Gap</th><th>Agent actions</th></tr></thead><tbody>{rows}</tbody></table>
</section>
</main>
<script>
async function copyText(id) {{
  const el = document.getElementById(id);
  await navigator.clipboard.writeText(el.textContent);
  const btn = document.querySelector('[data-copy="' + id + '"]');
  if (btn) {{ const old = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => btn.textContent = old, 1200); }}
}}
</script>
</body>
</html>
"""


def render_row(idx: int, row: dict[str, Any]) -> str:
    cmd_id = f"cmd_{safe_id(row['job_id'])}"
    script = escape(str(row.get("agent_script_path", "")))
    command_file = escape(str(row.get("agent_command_path", "")))
    prompt = escape(str(row.get("agent_prompt_path", "")))
    cmd = escape(str(row.get("agent_command", "")))
    warning_cls = "ok" if row.get("observed", 0) > 0 else "warn"
    return f"""<tr>
<td>{idx}</td>
<td><b>{escape(str(row['job_name']))}</b><br><code>{escape(str(row['job_id']))}</code><br><span class=\"small\">{escape(str(row['system']))} · {escape(str(row['decay_cause']))}</span></td>
<td><span class=\"{warning_cls}\">{escape(str(row['operator_warning']))}</span><br><span class=\"small\">last run {escape(str(row.get('last_run_at')))}</span></td>
<td>{row['expected']} / {row['observed']} / {row['missing']}<br><span class=\"small\">expected / observed / missing</span><br><code>{escape(str(row.get('expected_receipt_path') or ''))}</code></td>
<td>
<button data-copy=\"{cmd_id}\" onclick=\"copyText('{cmd_id}')\">Copy agent command</button><br>
<a href=\"file://{command_file}\"><button>One-click run (.command)</button></a><br>
<a href=\"file://{script}\"><button>Open shell script</button></a><br>
<a href=\"file://{prompt}\"><button>Open prompt</button></a>
<pre id=\"{cmd_id}\">{cmd}</pre>
</td>
</tr>"""


def safe_id(value: Any) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(value))[:80]
