import json
from pathlib import Path
from hermes_plus.config import HermesPlusConfig
from hermes_plus.cron_audit import audit_cron


def test_cron_audit_writes_receipts(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    cron = home / "cron"
    sessions.mkdir(parents=True)
    cron.mkdir(parents=True)
    (cron / "jobs.json").write_text(json.dumps({
        "jobs": [{
            "id": "abc123",
            "name": "hermes-cron-planet",
            "enabled": True,
            "state": "scheduled",
            "schedule": {"kind": "interval", "minutes": 60, "display": "every 60m"},
            "created_at": "2026-06-01T00:00:00+00:00",
            "last_run_at": "2026-06-29T01:00:00+00:00",
            "next_run_at": "2026-06-29T02:00:00+00:00",
            "last_status": "ok",
            "repeat": {"completed": 1},
            "prompt": "Hermes planet cron sensor"
        }]
    }))
    (sessions / "session_cron_abc123_20260629_010000.json").write_text("{}")
    cfg_file = tmp_path / "cfg.toml"
    cfg_file.write_text(f"""
[hermes]
home = "{home}"
sessions = "{sessions}"
state_db = "{home / 'state.db'}"
cron_jobs = "{cron / 'jobs.json'}"

[substrate]
root = "{tmp_path / 'substrate'}"
""")
    cfg = HermesPlusConfig.load(str(cfg_file))
    out = tmp_path / "audit.json"
    audit = audit_cron(cfg, lookback_days=1, out=out)
    assert out.exists()
    assert out.with_suffix(".jsonl").exists()
    assert audit["job_count"] == 1
    assert audit["jobs"][0]["expected_receipt_contract"]["schema"] == "hermes-plus-cron-job-receipt/v1"
    assert audit["jobs"][0]["system"] in {"universe_substrate", "misc"}
