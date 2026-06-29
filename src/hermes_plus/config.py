from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import tomllib


@dataclass(frozen=True)
class HermesPaths:
    home: Path
    sessions: Path
    state_db: Path
    cron_jobs: Path
    logs: Path


@dataclass(frozen=True)
class SubstratePaths:
    root: Path
    redact_text: bool = False


@dataclass(frozen=True)
class HermesPlusConfig:
    hermes: HermesPaths
    substrate: SubstratePaths

    @classmethod
    def load(cls, config_path: str | None = None, substrate_root: str | None = None) -> "HermesPlusConfig":
        path = find_config(config_path)
        raw = {}
        if path and path.exists():
            raw = tomllib.loads(path.read_text())
        hermes_home = expand(raw.get("hermes", {}).get("home", os.environ.get("HERMES_HOME", "~/.hermes")))
        sessions = expand(raw.get("hermes", {}).get("sessions", str(hermes_home / "sessions")))
        state_db = expand(raw.get("hermes", {}).get("state_db", str(hermes_home / "state.db")))
        cron_jobs = expand(raw.get("hermes", {}).get("cron_jobs", str(hermes_home / "cron" / "jobs.json")))
        logs = expand(raw.get("hermes", {}).get("logs", str(hermes_home / "logs")))
        root_value = substrate_root or raw.get("substrate", {}).get("root", "./.substrate")
        root = expand(root_value)
        redact = bool(raw.get("substrate", {}).get("redact_text", False))
        return cls(
            hermes=HermesPaths(home=hermes_home, sessions=sessions, state_db=state_db, cron_jobs=cron_jobs, logs=logs),
            substrate=SubstratePaths(root=root, redact_text=redact),
        )


def expand(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value))).resolve()


def find_config(config_path: str | None) -> Path | None:
    candidates: list[Path] = []
    if config_path:
        candidates.append(expand(config_path))
    if os.environ.get("HERMES_PLUS_CONFIG"):
        candidates.append(expand(os.environ["HERMES_PLUS_CONFIG"]))
    candidates.extend([Path.cwd() / "hermes-plus.toml", expand("~/.config/hermes-plus/config.toml")])
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None
