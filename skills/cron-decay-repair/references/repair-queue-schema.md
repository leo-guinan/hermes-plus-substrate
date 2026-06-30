# Repair queue schema and policy

## Queue inclusion policy

- Default: enabled jobs with `partial_receipt_gap` or `stale_scheduler_state` and some observed evidence.
- Excluded by default: zero-receipt dark jobs.
- Explicit opt-in required for dark jobs: `--active-system <name>` or `--active-job <id>` plus `--include-zero-receipt`.

## Artifact shapes

For each repair candidate, generate exactly:

1. `cron_repair_queue.json` row
2. HTML entry in `index.html`
3. Agent prompt markdown: scoped to one job, references `jobs.json`, session dumps, and preferences for smallest-safe instrumentation and local verification
4. Shell script: invokes `hermes chat -q '<prompt>'`
5. macOS `.command` file: opens Terminal and runs the shell script

## Output layout

```text
.substrate/views/<timestamped_run>/
  cron_repair_queue.json
  index.html
  agent_prompts/repair_<job_id>.md
  agent_scripts/repair_<job_id>.sh
  agent_commands/repair_<job_id>.command
```

Code and tests belong in the repo; live receipt data and generated operational artifacts stay under `.substrate/` (gitignored).
