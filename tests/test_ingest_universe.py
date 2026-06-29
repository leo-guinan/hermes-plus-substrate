import json
from pathlib import Path
from hermes_plus.config import HermesPlusConfig
from hermes_plus.ingest import ingest_sessions
from hermes_plus.universe import build_universe


def make_config(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "session_test.json").write_text(json.dumps({
        "session_id": "s1",
        "created_at": "2026-06-29T00:00:00Z",
        "messages": [
            {"role": "user", "content": "Build the trust substrate membrane and wormhole path credential."},
            {"role": "assistant", "content": "Use Hermes cron sessions and observations to generate suns and planets."},
            {"role": "tool", "content": "terminal output wrote /tmp/artifact.json"}
        ]
    }))
    cfg_file = tmp_path / "cfg.toml"
    cfg_file.write_text(f"""
[hermes]
home = "{home}"
sessions = "{sessions}"
state_db = "{home / 'state.db'}"
cron_jobs = "{home / 'cron/jobs.json'}"

[substrate]
root = "{tmp_path / 'substrate'}"
""")
    return HermesPlusConfig.load(str(cfg_file))


def test_ingest_and_build_universe(tmp_path):
    cfg = make_config(tmp_path)
    receipt = ingest_sessions(cfg)
    assert receipt["observations_written"] == 3
    universe = build_universe(cfg.substrate.root)
    assert universe["observation_count"] == 3
    assert universe["sun_count"] >= 1
    assert (cfg.substrate.root / "universe.json").exists()
