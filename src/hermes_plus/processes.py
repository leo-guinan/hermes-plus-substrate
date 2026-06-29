from __future__ import annotations

from pathlib import Path
from typing import Any
from .models import stable_hash, utc_now, write_json, read_json


def init_planet_process(root: Path, *, sun_id: str, planet_id: str, process_id: str, cadence: str, output: str, freshness_sla_seconds: int = 90000) -> dict[str, Any]:
    process = {
        "schema": "trust-substrate-planet-process/v1",
        "sun_id": sun_id,
        "planet_id": planet_id,
        "process_id": process_id,
        "cadence": cadence,
        "inputs": ["observations/**/*.observations.jsonl", "manifests/observation_meta.json"],
        "outputs": [{"path": output, "schema": "any-json/v1", "freshness_sla_seconds": freshness_sla_seconds, "required": True}],
        "receipt_path": "receipts/process_runs.jsonl",
        "sensor": {"process_id": f"sensor_{process_id}", "checks": ["exists", "fresh", "valid_json", "non_empty"], "failure_observation_type": "planet_process_failure"},
        "created_at": utc_now(),
    }
    base = root / "suns" / sun_id
    write_json(base / "processes" / f"proc-{planet_id}-{process_id}.json", process)
    manifest_path = base / "manifests" / "process_manifest.json"
    manifest = {"schema": "trust-substrate-process-manifest/v1", "processes": []}
    if manifest_path.exists():
        manifest = read_json(manifest_path)
    manifest["processes"] = [p for p in manifest.get("processes", []) if p.get("process_id") != process_id] + [process]
    write_json(manifest_path, manifest)
    return process
