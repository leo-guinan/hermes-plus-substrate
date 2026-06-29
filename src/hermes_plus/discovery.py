from __future__ import annotations

from pathlib import Path
from .config import HermesPlusConfig


def discover(config: HermesPlusConfig) -> dict:
    sessions = sorted(config.hermes.sessions.glob("session*.json")) if config.hermes.sessions.exists() else []
    cron_exists = config.hermes.cron_jobs.exists()
    state_exists = config.hermes.state_db.exists()
    logs_exists = config.hermes.logs.exists()
    return {
        "hermes_home": str(config.hermes.home),
        "sessions_path": str(config.hermes.sessions),
        "session_files": len(sessions),
        "state_db": {"path": str(config.hermes.state_db), "exists": state_exists},
        "cron_jobs": {"path": str(config.hermes.cron_jobs), "exists": cron_exists},
        "logs": {"path": str(config.hermes.logs), "exists": logs_exists},
        "substrate_root": str(config.substrate.root),
    }
