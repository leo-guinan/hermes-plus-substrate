# Hermes+ Skill Setup

Install the Hermes+ substrate skills into your Hermes profile.

## Prerequisites

- Python 3.11+
- Hermes Agent installed
- Git (optional, for cloning this repo)

## Install the Python package

```bash
git clone https://github.com/leo-guinan/hermes-plus-substrate.git
cd hermes-plus-substrate
pip install -e .
```

This installs the `hermes-plus` CLI into your environment.

## Install the skills

Copy the skills from this repo into your Hermes skills directory:

```bash
cp -r skills/cron-decay-repair ~/.hermes/skills/operations/
cp -r skills/public-media-automation-guardrails ~/.hermes/skills/media/
```

Or install directly from raw GitHub URLs:

```bash
hermes skills install https://raw.githubusercontent.com/leo-guinan/hermes-plus-substrate/main/skills/cron-decay-repair/SKILL.md --category operations
hermes skills install https://raw.githubusercontent.com/leo-guinan/hermes-plus-substrate/main/skills/public-media-automation-guardrails/SKILL.md --category media
```

## Verify

```bash
hermes-plus --help
hermes skills list | grep cron-decay-repair
```

## What the skills do

- `cron-decay-repair`: Diagnoses cron decay, builds repair queues, dispatches scoped agent fixes with honest blocker ledgers.
- `public-media-automation-guardrails`: Prevents slop in generated media; includes offline demo fallback pattern and persona voice verification.
