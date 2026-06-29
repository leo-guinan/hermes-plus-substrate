import json
from hermes_plus.config import HermesPlusConfig
from hermes_plus.cron_repair_queue import build_cron_repair_queue


def test_cron_repair_queue_defaults_to_active_partial_receipt_jobs(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    cron = home / "cron"
    sessions.mkdir(parents=True)
    cron.mkdir(parents=True)
    (cron / "jobs.json").write_text('{"jobs": []}')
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
    decay_view = tmp_path / "decay.json"
    decay_view.write_text(json.dumps({
        "schema": "hermes-plus-cron-decay-view/v1",
        "generated_at": "2026-06-29T00:00:00Z",
        "lookback_days": 7,
        "artifacts": {"json": str(decay_view)},
        "systems": [
            {
                "system": "linkedin",
                "recommended_action": "tighten_receipt_contracts",
                "jobs": [{
                    "id": "partial123",
                    "name": "linkedin-poster",
                    "enabled": True,
                    "decay_cause": "partial_receipt_gap",
                    "expected": 10,
                    "observed": 2,
                    "missing": 8,
                    "cron_rate": 0.2,
                    "expected_receipt_path": "receipts/cron/partial123/YYYY.json",
                    "observed_session_files": ["/tmp/session_cron_partial123.json"],
                }],
            },
            {
                "system": "token_monitoring",
                "recommended_action": "instrument_or_pause_zero_receipt_jobs",
                "jobs": [{
                    "id": "dark123",
                    "name": "dark token monitor",
                    "enabled": True,
                    "decay_cause": "no_receipts_for_expected_runs",
                    "expected": 10,
                    "observed": 0,
                    "missing": 10,
                    "expected_receipt_path": "receipts/cron/dark123/YYYY.json",
                }],
            },
        ],
    }))

    out_dir = tmp_path / "repair"
    queue = build_cron_repair_queue(cfg, decay_view_path=decay_view, out_dir=out_dir)

    assert queue["count"] == 1
    assert queue["items"][0]["job_id"] == "partial123"
    assert "dark123" not in json.dumps(queue)
    assert (out_dir / "index.html").exists()
    assert (out_dir / "cron_repair_queue.json").exists()
    assert (out_dir / "agent_prompts" / "repair_partial123.md").exists()
    assert (out_dir / "agent_scripts" / "repair_partial123.sh").exists()
    assert (out_dir / "agent_commands" / "repair_partial123.command").exists()
    assert "hermes chat -q" in queue["items"][0]["agent_command"]
    assert queue["items"][0]["agent_command_path"].endswith("repair_partial123.command")


def test_cron_repair_queue_allows_explicit_dark_job_selection(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    cron = home / "cron"
    sessions.mkdir(parents=True)
    cron.mkdir(parents=True)
    (cron / "jobs.json").write_text('{"jobs": []}')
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
    decay_view = tmp_path / "decay.json"
    decay_view.write_text(json.dumps({
        "lookback_days": 7,
        "systems": [{
            "system": "token_monitoring",
            "recommended_action": "instrument_or_pause_zero_receipt_jobs",
            "jobs": [{
                "id": "dark123",
                "name": "dark token monitor",
                "enabled": True,
                "decay_cause": "no_receipts_for_expected_runs",
                "expected": 10,
                "observed": 0,
                "missing": 10,
            }],
        }],
    }))

    queue = build_cron_repair_queue(
        cfg,
        decay_view_path=decay_view,
        out_dir=tmp_path / "repair",
        active_jobs=["dark123"],
        include_zero_receipt=True,
    )

    assert queue["count"] == 1
    assert queue["items"][0]["operator_warning"].startswith("dark job")
