import json
from hermes_plus.config import HermesPlusConfig
from hermes_plus.cron_decay_view import build_cron_decay_view


def test_cron_decay_view_names_zero_receipt_jobs_and_writes_html(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    cron = home / "cron"
    sessions.mkdir(parents=True)
    cron.mkdir(parents=True)
    (cron / "jobs.json").write_text(json.dumps({
        "jobs": [
            {
                "id": "zero123",
                "name": "myaicofounder site intake heartbeat",
                "enabled": True,
                "state": "scheduled",
                "schedule": {"kind": "cron", "expr": "0 9 * * *", "display": "daily at 9"},
                "created_at": "2026-06-01T00:00:00+00:00",
                "last_run_at": "2026-06-29T09:00:00+00:00",
                "last_status": "ok",
                "prompt": "intake heartbeat lead check",
            },
            {
                "id": "paused123",
                "name": "old arc agi specialist",
                "enabled": False,
                "state": "paused",
                "schedule": {"kind": "interval", "minutes": 60, "display": "hourly"},
                "created_at": "2026-06-01T00:00:00+00:00",
                "prompt": "arc-agi solver",
            },
        ]
    }))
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
    out_dir = tmp_path / "view"
    view = build_cron_decay_view(cfg, lookback_days=1, out_dir=out_dir)

    assert (out_dir / "cron_decay_view.json").exists()
    assert (out_dir / "index.html").exists()
    assert view["totals"]["enabled_zero_receipt_jobs"] == 1
    assert view["recycle_queue"][0]["job_id"] == "zero123"
    system = next(s for s in view["systems"] if s["system"] == "outreach_intake")
    assert system["zero_receipt_enabled_jobs"] == 1
    html = (out_dir / "index.html").read_text()
    assert "myaicofounder site intake heartbeat" in html
    assert "no_receipts_for_expected_runs" in html
