# Decay cause classifications

- `no_receipts_for_expected_runs` — enabled job, expected many fires, zero receipts
- `partial_receipt_gap` — some receipts observed but significant gap remains
- `paused_or_dead` — job is paused or scheduler shows no recent runs
- `stale_scheduler_state` — scheduler itself is not running recent jobs
- `none_detected` — healthy receipt discipline

## Default policy

- Decay view names all jobs and classifies them
- Repair queue defaults to active jobs only (enabled job with observed evidence)
- Dark zero-receipt jobs excluded unless explicitly selected
