# Demo Capture Pattern — Cron Repair

Use the controller/fleet wrapper pattern for repeatable recordings.

## Controller script

`scripts/demo_controller.sh`

```bash
bash scripts/demo_controller.sh <job_id> <stage>
```

Stages:
- `token_monitor` → runs `demo_whitemirror_token_monitor.sh`
- `openhome` → runs `demo_update_openhome_context.sh`

Behavior:
- Opens Terminal for the run
- Captures a terminal typescript via `script -q`
- Tail-watches for `^DEMO_END ` with a timeout
- Prints captured paths

## Recorder script

`scripts/record_demo_session.sh`

```bash
bash scripts/record_demo_session.sh /path/to/demo_<job>.command <extra_label>
```

Behavior:
- Auto-detects avfoundation capture screen device
- Starts ffmpeg in background
- Opens the demo controller in Terminal
- Stops when controller exits after `DEMO_END`
- Cleans up ffmpeg via `trap cleanup EXIT`
- Writes timestamped `.mp4`, `.typescript`, `.log`

## Pitfalls

- Do not hardcode avfoundation device index `4`. Enumerate with `ffmpeg -f avfoundation -list_devices true -i ''`.
- Do not control recording by ffmpeg PID. `ps -p` succeeds while ffmpeg is healthy; recording never stops. Use `DEMO_END` marker in the typescript instead.
- If avfoundation access fails when launched via `open -a Terminal.app`, use an offline demo package generated from real artifacts (cue sheet, narration script, pre-filled Discord/tweet/form text).
- If Terminal closes immediately, add a final `read -r _` to the controller so the window stays open after completion.

## Offline demo package (falls back when live capture fails)

Generate:
- timed cue sheet mapped to real artifact paths
- narration script with exact timing
- tweet, Discord, and form text pre-filled from real results
- links to actual generated files (wrappers, scripts, config patches)

Example references:
- `demo_offline_package.md` from recent `cron_repair_queue_7d` session
