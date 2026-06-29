# Architecture

Hermes+ is a reader and materializer, not a Hermes fork.

## Boundary

Hermes owns:

- agent execution
- tools
- sessions
- cron scheduling
- profiles
- memory

Hermes+ owns:

- source discovery
- append-only observation ledgers
- universe materialization
- planet process manifests
- local sensors for expected artifacts

## Standard locations

Hermes+ probes these by default:

- `~/.hermes/sessions/*.json`
- `~/.hermes/state.db`
- `~/.hermes/cron/jobs.json`
- `~/.hermes/logs/`

Every path is configurable. Standard location discovery is a convenience, not a coupling contract.

## Data flow

```text
Hermes traces -> source adapters -> observations -> sun ledgers -> universe.json
                                             -> planet manifests -> process sensors
```

## Append-only rule

Observation JSONL files are append-only. Derived files can be replaced if they include the observation hash-chain head they were generated from.

## Why local sensors

Global dashboards lie by omission. A local sensor checks the declared output of a declared process. If the artifact is missing, stale, empty, or schema-invalid, it writes a failure observation.
