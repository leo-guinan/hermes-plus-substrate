# Hermes+ Substrate

A loosely-coupled Trust Substrate OS layer for Hermes-style agent environments.

Hermes+ does not import Hermes internals. It looks for durable traces in standard locations (`~/.hermes/sessions`, `~/.hermes/state.db`, `~/.hermes/cron/jobs.json`) and lets every path be overridden by config or CLI flags.

It turns agent history into a local universe:

- observations: append-only impressions left by sessions, tools, cron jobs, and artifacts
- suns: energy wells where work repeatedly goes
- planets: local attractors inside suns
- beamlines: explanations for why a planet exists
- processes: planet-owned cron/process contracts
- sensors: local checks that expected artifacts appeared where promised

The product boundary is deliberate: Hermes runs the agent. Hermes+ reads the tracks.

## Install for development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## Quick smoke loop

```bash
hermes-plus doctor
hermes-plus discover
hermes-plus ingest --days 30 --out .substrate
hermes-plus build-universe --root .substrate
hermes-plus init-planet-process \
  --root .substrate \
  --sun sun_hermes_agent \
  --planet planet_cron_jobs \
  --process daily_cron_health \
  --cadence '0 6 * * *' \
  --output artifacts/cron/daily-health.json
hermes-plus check --root .substrate
```

## Config

Default config search order:

1. `--config <path>`
2. `HERMES_PLUS_CONFIG`
3. `./hermes-plus.toml`
4. `~/.config/hermes-plus/config.toml`
5. built-in defaults

Example:

```toml
[hermes]
home = "~/.hermes"
sessions = "~/.hermes/sessions"
state_db = "~/.hermes/state.db"
cron_jobs = "~/.hermes/cron/jobs.json"

[substrate]
root = "./.substrate"
redact_text = false
```

## Local consistency rule

A planet can own scheduled work only if that work is locally checkable.

Each process declares:

- cadence
- inputs
- outputs
- schemas
- freshness SLA
- receipt path
- sensor checks

A sensor should be able to say PASS/FAIL from disk alone. No memory. No vibes. No archaeology through yesterday's dashboard.
