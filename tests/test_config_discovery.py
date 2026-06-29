from pathlib import Path
from hermes_plus.config import HermesPlusConfig
from hermes_plus.discovery import discover


def test_config_uses_overrides(tmp_path):
    home = tmp_path / "hermes"
    sessions = home / "sessions"
    sessions.mkdir(parents=True)
    cfg_file = tmp_path / "hermes-plus.toml"
    cfg_file.write_text(f"""
[hermes]
home = "{home}"
sessions = "{sessions}"
state_db = "{home / 'state.db'}"
cron_jobs = "{home / 'cron/jobs.json'}"

[substrate]
root = "{tmp_path / 'substrate'}"
""")
    cfg = HermesPlusConfig.load(str(cfg_file))
    info = discover(cfg)
    assert info["sessions_path"] == str(sessions.resolve())
    assert info["session_files"] == 0
