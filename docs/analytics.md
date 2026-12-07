# Analytics

Analytics is implemented as an append-only event stream with derived CSV
projections. Instrumentation records facts; aggregation builds every summary
from those facts. This separation makes the output reproducible and lets new
tables be added without changing the agent or orchestrator control flow.

## Enabling and exporting

`AnalyticsRecorder` is created by each workflow and injected into its agents and
orchestrator. The orchestrator starts a run on the first turn and exports it when
the queue finishes, stops at the event limit, or raises an error.

Set `ANALYTICS_ENABLED=false` to make every recorder method a no-op. The output
directory is only created on export. Set `ANALYTICS_CAPTURE_CONTENT=true` only
when the resulting plaintext prompts, messages and tool payloads are safe to
store.

A recorder can also be exported explicitly:

```python
from matura.analytics import AnalyticsRecorder

recorder = AnalyticsRecorder(workflow_name="example")
# pass recorder=... to agents and to Orchestrator
run_directory = recorder.export()
```

The directory is named from the local export timestamp and the first eight
characters of the run ID. Repeated exports to the same explicit directory
overwrite files atomically.

## Output catalogue

Each run directory contains these canonical tables:

| File | Contents |
| --- | --- |
| `manifest.csv` | Schema version, run identity, configuration and table list |
| `events.csv` | Canonical append-only event stream, when enabled |
| `run_summary.csv` | Run duration, task statuses, totals, token usage and failure counters |
| `agent_summary.csv` | Per-agent turns, tasks, requests, tools, guardrails and messages |
| `team_summary.csv` | Team-level rollups of agent activity |
| `model_summary.csv` | Per-model request, token, latency and failure totals |
| `turns.csv` | One row per agent turn, including context and outcome metadata |
| `tasks.csv` | Task tree, queue wait, execution duration and child status |
| `requests.csv` | One row per model request attempt |
| `tool_calls.csv` | One row per tool attempt, including result previews and guardrails |
| `guardrail_events.csv` | One row per limit violation, warning or escalation |
| `messages.csv` | Email-like messages shared between agents |
| `threads.csv` | Thread participants, message counts and cross-team flags |
| `context.csv` | Context-load and context-unload operations |

Convenience projections are written below `agents/` as
`<agent>_summary.csv` and `<agent>_turns.csv`. An agent ID such as `coder@dev`
becomes `coder__dev` in the filename.

`run_summary.csv`, `agent_summary.csv`, `team_summary.csv` and
`model_summary.csv` include one counter column per guardrail type. The stable
schema constants and column order live in
`src/matura/analytics/events.py`.

## Event model

Every event has:

- `event_id`, `run_id` and an ISO-8601 UTC `timestamp_utc`
- `event_type` from the `EventType` enum
- optional `turn_id`, `task_id` and `agent_id`
- `schema_version`
- `payload_json`, a compact JSON object with event-specific fields

The recorder also maintains context across asynchronous capability hooks. An
active turn identifies the current task and agent, and an active tool context
connects guardrail metadata to the tool attempt that caused it.

## Human review workflow

`analytics/human_analysis.csv` is a place for manual ratings of a run. To move
the latest run's log into its export directory, copy the human ratings and render
the HTML summary, run:

```bash
make post
```

The target uses the first directory under `analytics/`. Adjust the command in
the Makefile if you keep runs under a directory.
