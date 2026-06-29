from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json

from .models import utc_now


def check_processes(root: Path) -> dict[str, Any]:
    results = []
    for manifest_path in sorted((root / "suns").glob("*/manifests/process_manifest.json")) if (root / "suns").exists() else []:
        sun_root = manifest_path.parents[1]
        manifest = json.loads(manifest_path.read_text())
        for process in manifest.get("processes", []):
            results.append(check_process(sun_root, process))
    failures = [r for r in results if r["status"] != "pass"]
    receipt = {"schema": "trust-substrate-sensor-run/v1", "checked_at": utc_now(), "status": "fail" if failures else "pass", "checked": len(results), "failures": len(failures), "results": results}
    receipt_path = root / "receipts" / "last_sensor_check.json"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    if failures:
        fail_path = root / "receipts" / "sensor_failures.jsonl"
        with fail_path.open("a", encoding="utf-8") as fh:
            for failure in failures:
                fh.write(json.dumps({"observed_at": utc_now(), "type": "planet_process_failure", "failure": failure}, sort_keys=True) + "\n")
    return receipt


def check_process(sun_root: Path, process: dict[str, Any]) -> dict[str, Any]:
    checks = []
    status = "pass"
    for output in process.get("outputs", []):
        rel = output.get("path")
        path = sun_root / rel
        required = output.get("required", True)
        if not path.exists():
            checks.append({"check": "exists", "path": rel, "status": "fail" if required else "warn"})
            if required:
                status = "fail"
            continue
        checks.append({"check": "exists", "path": rel, "status": "pass"})
        if path.stat().st_size == 0:
            checks.append({"check": "non_empty", "path": rel, "status": "fail"})
            status = "fail"
        else:
            checks.append({"check": "non_empty", "path": rel, "status": "pass"})
        try:
            json.loads(path.read_text())
            checks.append({"check": "valid_json", "path": rel, "status": "pass"})
        except Exception as exc:
            checks.append({"check": "valid_json", "path": rel, "status": "fail", "error": str(exc)})
            status = "fail"
        sla = output.get("freshness_sla_seconds")
        if sla:
            age = datetime.now(timezone.utc).timestamp() - path.stat().st_mtime
            ok = age <= int(sla)
            checks.append({"check": "fresh", "path": rel, "status": "pass" if ok else "fail", "age_seconds": round(age, 2), "sla_seconds": int(sla)})
            if not ok:
                status = "fail"
    return {"sun_id": process.get("sun_id"), "planet_id": process.get("planet_id"), "process_id": process.get("process_id"), "status": status, "checks": checks}
