from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Any
import json
import re

from .config import HermesPlusConfig
from .models import Observation, stable_hash, utc_now, write_json

PATH_RE = re.compile(r"(?:/Users/[^\s`'\"]+|~?/[^\s`'\"]+)")
URL_RE = re.compile(r"https?://[^\s)]+")

SUN_RULES: list[tuple[str, list[str]]] = [
    ("sun_trust_substrate_os", ["trust substrate", "membrane", "wormhole", "geodesic", "path-credential", "substrate"]),
    ("sun_universe_generator", ["universe", "sun", "planet", "beamline", "solar", "attractor"]),
    ("sun_hermes_agent", ["hermes", "cron", "skill", "session", "tool", "gateway", "profile"]),
    ("sun_arc_closure", ["arc", "closure", "quaternion", "agi"]),
    ("sun_kaggle", ["kaggle", "leaderboard", "submission", "notebook"]),
    ("sun_media_pipeline", ["youtube", "video", "shorts", "transcript", "suno"]),
    ("sun_deployment_ops", ["vps", "cloudflare", "deploy", "nginx", "pm2", "wrangler"]),
]


def ingest_sessions(config: HermesPlusConfig, days: int | None = None) -> dict[str, Any]:
    root = config.substrate.root
    root.mkdir(parents=True, exist_ok=True)
    cutoff = None
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    observations: list[Observation] = []
    for session_path in sorted(config.hermes.sessions.glob("session*.json")):
        observations.extend(parse_session_file(session_path, cutoff=cutoff, redact_text=config.substrate.redact_text))
    written = append_observations(root, observations)
    meta = {
        "schema": "hermes-plus-ingest-receipt/v1",
        "generated_at": utc_now(),
        "source": str(config.hermes.sessions),
        "observations_seen": len(observations),
        "observations_written": written,
    }
    write_json(root / "receipts" / "last_ingest.json", meta)
    return meta


def parse_session_file(path: Path, cutoff: datetime | None = None, redact_text: bool = False) -> list[Observation]:
    try:
        data = json.loads(path.read_text())
    except Exception:
        return []
    messages = extract_messages(data)
    out: list[Observation] = []
    session_id = str(data.get("session_id") or data.get("id") or path.stem)
    for idx, msg in enumerate(messages):
        role = str(msg.get("role") or msg.get("type") or "unknown")
        text = stringify_content(msg.get("content", msg.get("text", "")))
        created = str(msg.get("created_at") or msg.get("timestamp") or data.get("created_at") or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat())
        observed_at = normalize_time(created)
        if cutoff and parse_time(observed_at) and parse_time(observed_at) < cutoff:
            continue
        modality = infer_modality(msg, text)
        features = {
            "paths": PATH_RE.findall(text)[:20],
            "urls": URL_RE.findall(text)[:20],
            "error_flag": any(term in text.lower() for term in ["traceback", "error", "failed", "exception"]),
            "external_side_effect": any(term in text.lower() for term in ["deploy", "submit", "send", "upload", "post "]),
        }
        stored_text = "[redacted]" if redact_text else text[:8000]
        sun_hint = classify_sun(text)
        out.append(Observation.create(
            source="hermes.sessions.json",
            source_ref={"session_id": session_id, "message_index": idx, "path": str(path)},
            observed_at=observed_at,
            actor_role=role,
            modality=modality,
            text=stored_text,
            features=features,
            sun_hint=sun_hint,
        ))
    return out


def extract_messages(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        for key in ["messages", "conversation", "turns", "events"]:
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def stringify_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or item))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    if isinstance(content, dict):
        return json.dumps(content, sort_keys=True, ensure_ascii=False)
    return str(content)


def normalize_time(value: str) -> str:
    if value.endswith("Z"):
        return value
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return utc_now()


def parse_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def infer_modality(msg: dict[str, Any], text: str) -> str:
    if "tool" in str(msg.get("role", "")).lower() or "tool_call" in text:
        return "tool_call" if "call" in text[:200].lower() else "tool_result"
    if any(term in text.lower() for term in ["traceback", "exception", "exit_code"]):
        return "error"
    return "text"


def classify_sun(text: str) -> str:
    lower = text.lower()
    best = ("sun_misc", 0)
    for sun, terms in SUN_RULES:
        score = sum(1 for term in terms if term in lower)
        if score > best[1]:
            best = (sun, score)
    return best[0]


def append_observations(root: Path, observations: Iterable[Observation]) -> int:
    seen_path = root / "manifests" / "observation_seen_hashes.txt"
    seen_path.parent.mkdir(parents=True, exist_ok=True)
    seen = set(seen_path.read_text().splitlines()) if seen_path.exists() else set()
    new_hashes = []
    count = 0
    for obs in observations:
        if obs.hash in seen:
            continue
        day = obs.observed_at[:10]
        year, month, _ = day.split("-")
        shard = root / "observations" / year / month / f"{day}.observations.jsonl"
        shard.parent.mkdir(parents=True, exist_ok=True)
        with shard.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(obs.to_dict(), sort_keys=True, ensure_ascii=True) + "\n")
        new_hashes.append(obs.hash)
        count += 1
    if new_hashes:
        with seen_path.open("a", encoding="utf-8") as fh:
            for h in new_hashes:
                fh.write(h + "\n")
    update_observation_meta(root)
    return count


def update_observation_meta(root: Path) -> None:
    shards = sorted((root / "observations").glob("**/*.observations.jsonl")) if (root / "observations").exists() else []
    rows = 0
    head = ""
    shard_meta = []
    for shard in shards:
        lines = [line for line in shard.read_text().splitlines() if line.strip()]
        rows += len(lines)
        sha = stable_hash(lines)
        shard_meta.append({"path": str(shard.relative_to(root)), "rows": len(lines), "sha256": sha})
        for line in lines:
            obj = json.loads(line)
            head = stable_hash({"prev": head, "hash": obj.get("hash")})
    write_json(root / "manifests" / "observation_meta.json", {
        "schema": "trust-substrate-observation-meta/v1",
        "observation_count": rows,
        "hash_chain_head": head,
        "date_shards": shard_meta,
        "generated_at": utc_now(),
    })
