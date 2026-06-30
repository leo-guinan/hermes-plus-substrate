---
name: cron-decay-repair
title: Cron Decay Repair
description: Class-level workflow for diagnosing, triaging, and repairing decay in agent cron fleets. Covers audit, decay view construction, active repair queue generation, scoped agent prompt/script creation, verification, and non-interactive demo capture for hackathon-style submissions.
---

# Cron Decay Repair

## When to activate

- Operator asks for cron audit, decay diagnosis, receipt gap analysis, or repair queue
- Operator wants to dispatch agents to fix missing/incomplete cron receipts or instrumentation
- Operator needs a demo video of self-healing agent infrastructure

## Core workflow

1. Run a cron audit across a lookback period (default 7 days). Compute expected fires from schedule, observed fires from receipts/sessions, and classify decay causes.
2. Build a system-grouped decay view in HTML/JSON with a recycle queue for genuinely dead systems.
3. Build an active-only repair queue: enabled jobs with partial or stale receipt evidence only. Exclude dark zero-receipt jobs by default; require explicit `--active-system`/`--active-job` + `--include-zero-receipt` to pull them in.
4. For each repair candidate, generate five artifacts: JSON row, HTML entry, agent prompt markdown, shell script, and a macOS `.command` one-click launcher.
5. Agent prompts must stay scoped to exactly one job and request the smallest safe instrumentation change plus local verification. Explicitly forbid pausing/deleting unrelated jobs.
6. After a repair agent completes: validate that shared configs (`jobs.json`) still parse, confirm only the target job diverged from the pre-edit backup, restore accidental divergence from `.curator_backups`, and publish an honest blocker rather than fake success.

## Key principles

- Repair the living. Recycle the ghosts.
- One job per agent run. Scope is the safety constraint.
- Verification before claim. Never report success without a local test.
- Honest blockers. If the underlying job needs credentials or network, record that instead of faking success.

## Controller/fleet wrapper pattern

For multiple demo stages or repeatable recordings, use a controller script that:
1. Accepts `<job_id>` and `<stage>` (`token_monitor` | `openhome`)
2. Runs the stage-specific demo script inside `script -q`
3. Tail-watches the demo log for `^DEMO_END `
4. Exits cleanly so the recording wrapper can stop ffmpeg automatically

This avoids hardcoding the stage in the `.command` launcher and lets you re-record any stage by changing one argument.

## Troubleshooting

- `ffmpeg avfoundation` device index `4` is not reliable across contexts. Auto-detect with:
  `ffmpeg -f avfoundation -list_devices true -i '' | awk -F'[][]' '/Capture screen/ {print $2; exit}'`
- If recording still fails due to avfoundation access restrictions (common when launched via `open -a Terminal.app`), build an offline demo package from real artifacts (repair logs, generated files, code changes) and narrate that instead.
- If ffmpeg exits with code 251 instead of 0, the `trap cleanup EXIT` path was bypassed. The controller-based marker fix resolves this by decoupling recording lifecycle from ffmpeg's exit status.

## Offline demo package

When live screen capture is blocked, generate an offline reference package:
- timed cue sheet mapped to real artifact paths
- narration script with exact timing
- tweet, Discord, and form text pre-filled from real results
- links to actual generated files (wrappers, scripts, config patches)

This is not a fallback in quality — it is a verifiable reference that reviewers can inspect directly.

Pitfall: `script -q` output is not counted as a TTY, so any interactive code agent run may misbehave. Prefer non-interactive repair scripts that already exit cleanly.

Pitfall: do not rely on ffmpeg PID exit to stop recording. Use a marker-based stop (`DEMO_END` in the typescript) with a timeout.

## Output locations

- Operational artifacts go under `.substrate/views/<timestamped_run>/`
- Commit code and tests; do not commit live receipt data or logs.

## Cross-skill overlap

This skill overlaps with `hermes-cron-reliability`. Both cover cron audit/decay/repair/demo. Prefer `cron-decay-repair` for the agent-cron-agnostic pattern; prefer `hermes-cron-reliability` for Hermes-native end-to-end flows. Future consolidation should likely merge them.

## References

- `references/decay-causes.md` — decay classification taxonomy and policy
- `references/demo-capture-pattern.md` — controller pattern, marker-based lifecycle control, offline fallback
- `references/repair-queue-schema.md` — JSON and prompt shapes for repair artifacts
