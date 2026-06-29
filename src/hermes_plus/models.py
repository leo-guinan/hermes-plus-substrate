from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib
import json


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def stable_hash(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


@dataclass
class Observation:
    schema: str
    observation_id: str
    source: str
    source_ref: dict[str, Any]
    observed_at: str
    actor_role: str
    modality: str
    text: str
    features: dict[str, Any]
    energy: dict[str, float]
    hash: str
    sun_hint: str | None = None

    @classmethod
    def create(
        cls,
        *,
        source: str,
        source_ref: dict[str, Any],
        observed_at: str,
        actor_role: str,
        modality: str,
        text: str,
        features: dict[str, Any] | None = None,
        sun_hint: str | None = None,
    ) -> "Observation":
        features = features or {}
        energy = estimate_energy(actor_role=actor_role, modality=modality, text=text, features=features)
        base = {
            "schema": "trust-substrate-observation/v1",
            "source": source,
            "source_ref": source_ref,
            "observed_at": observed_at,
            "actor_role": actor_role,
            "modality": modality,
            "text": text,
            "features": features,
            "energy": energy,
            "sun_hint": sun_hint,
        }
        h = stable_hash(base)
        return cls(observation_id=f"obs_{h[:24]}", hash=h, **base)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def estimate_energy(*, actor_role: str, modality: str, text: str, features: dict[str, Any]) -> dict[str, float]:
    tokens = max(1, len(text.split()))
    attention = min(10.0, tokens / 250.0)
    compute = 0.0
    risk = 0.0
    artifact = 0.0
    coordination = 0.0
    if actor_role == "tool" or modality in {"tool_call", "tool_result"}:
        compute += 1.5
    if features.get("error_flag"):
        risk += 2.0
    if features.get("external_side_effect"):
        risk += 3.0
    if features.get("paths"):
        artifact += min(5.0, len(features.get("paths", [])) * 0.75)
    if features.get("urls"):
        coordination += min(3.0, len(features.get("urls", [])) * 0.5)
    total = attention + compute + risk + artifact + coordination
    return {
        "attention": round(attention, 4),
        "compute": round(compute, 4),
        "risk": round(risk, 4),
        "artifact": round(artifact, 4),
        "coordination": round(coordination, 4),
        "total": round(total, 4),
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())
