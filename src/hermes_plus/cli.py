from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import HermesPlusConfig
from .discovery import discover
from .ingest import ingest_sessions
from .universe import build_universe
from .processes import init_planet_process
from .sensors import check_processes
from .cron_audit import audit_cron
from .cron_decay_view import build_cron_decay_view
from .cron_repair_queue import build_cron_repair_queue


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hermes-plus", description="Hermes+ Trust Substrate OS tools")
    parser.add_argument("--config", help="Path to hermes-plus.toml")
    parser.add_argument("--root", help="Substrate output root override")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor")
    sub.add_parser("discover")

    ingest = sub.add_parser("ingest")
    ingest.add_argument("--days", type=int)
    ingest.add_argument("--out", help="Output substrate root")

    build = sub.add_parser("build-universe")
    build.add_argument("--root", help="Substrate root")

    proc = sub.add_parser("init-planet-process")
    proc.add_argument("--root", required=True)
    proc.add_argument("--sun", required=True)
    proc.add_argument("--planet", required=True)
    proc.add_argument("--process", required=True)
    proc.add_argument("--cadence", required=True)
    proc.add_argument("--output", required=True)
    proc.add_argument("--freshness-sla-seconds", type=int, default=90000)

    check = sub.add_parser("check")
    check.add_argument("--root", help="Substrate root")

    audit = sub.add_parser("audit-cron")
    audit.add_argument("--lookback-days", type=int, default=7)
    audit.add_argument("--out", help="Receipt output path")

    decay = sub.add_parser("cron-decay-view")
    decay.add_argument("--lookback-days", type=int, default=7)
    decay.add_argument("--audit", help="Existing cron audit JSON to render instead of re-auditing")
    decay.add_argument("--out-dir", help="Directory for cron decay JSON + HTML view")

    repair = sub.add_parser("cron-repair-queue")
    repair.add_argument("--lookback-days", type=int, default=7)
    repair.add_argument("--decay-view", help="Existing cron decay view JSON to use")
    repair.add_argument("--out-dir", help="Directory for repair queue JSON + HTML + agent prompts")
    repair.add_argument("--active-system", action="append", default=[], help="System actively being inspected; may repeat")
    repair.add_argument("--active-job", action="append", default=[], help="Job id actively being inspected; may repeat")
    repair.add_argument("--include-zero-receipt", action="store_true", help="Allow explicitly selected dark zero-receipt jobs into the repair queue")
    repair.add_argument("--limit", type=int, default=25)

    args = parser.parse_args(argv)
    root_override = getattr(args, "root", None)
    if args.cmd == "ingest":
        root_override = getattr(args, "out", None) or root_override
    cfg = HermesPlusConfig.load(args.config, substrate_root=root_override)

    if args.cmd == "doctor":
        info = discover(cfg)
        info["status"] = "pass" if info["session_files"] >= 0 else "fail"
        print(json.dumps(info, indent=2, sort_keys=True))
        return 0
    if args.cmd == "discover":
        print(json.dumps(discover(cfg), indent=2, sort_keys=True))
        return 0
    if args.cmd == "ingest":
        print(json.dumps(ingest_sessions(cfg, days=args.days), indent=2, sort_keys=True))
        return 0
    if args.cmd == "build-universe":
        print(json.dumps(build_universe(cfg.substrate.root), indent=2, sort_keys=True))
        return 0
    if args.cmd == "init-planet-process":
        print(json.dumps(init_planet_process(
            cfg.substrate.root,
            sun_id=args.sun,
            planet_id=args.planet,
            process_id=args.process,
            cadence=args.cadence,
            output=args.output,
            freshness_sla_seconds=args.freshness_sla_seconds,
        ), indent=2, sort_keys=True))
        return 0
    if args.cmd == "check":
        print(json.dumps(check_processes(cfg.substrate.root), indent=2, sort_keys=True))
        return 0
    if args.cmd == "audit-cron":
        out_path = Path(args.out).expanduser().resolve() if args.out else None
        print(json.dumps(audit_cron(cfg, lookback_days=args.lookback_days, out=out_path), indent=2, sort_keys=True))
        return 0
    if args.cmd == "cron-decay-view":
        audit_path = Path(args.audit).expanduser().resolve() if args.audit else None
        out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
        print(json.dumps(build_cron_decay_view(cfg, lookback_days=args.lookback_days, audit_path=audit_path, out_dir=out_dir), indent=2, sort_keys=True))
        return 0
    if args.cmd == "cron-repair-queue":
        decay_view_path = Path(args.decay_view).expanduser().resolve() if args.decay_view else None
        out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
        print(json.dumps(build_cron_repair_queue(
            cfg,
            lookback_days=args.lookback_days,
            decay_view_path=decay_view_path,
            out_dir=out_dir,
            active_systems=args.active_system,
            active_jobs=args.active_job,
            include_zero_receipt=args.include_zero_receipt,
            limit=args.limit,
        ), indent=2, sort_keys=True))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
