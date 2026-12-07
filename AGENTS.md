# AGENTS.md

> Quick orientation for AI agents working in this repository. Read this first,
> then inspect the files relevant to your task. The working tree may contain
> uncommitted work; check `git status` before assuming `HEAD` is current.

## 1. What This Project Is

This is Victor Sparleanu's Matura project in informatics at Kantonsschule Zug.
It has two closely related parts:

1. **Algonaut**: a synchronous Python multi-agent orchestration system. A CEO
   agent delegates through team leads to specialist workers. Every handoff is a
   concrete task plus an email-like conversation thread.
2. **The written paper and process journal**: Typst documents under `writing/`
   describing motivation, research questions, architecture, implementation and
   evaluation. The paper is titled _When Bots Build the Product: Process and
   Performance of Agentic AI Teams_.

The paper's guiding research questions are:

- To what extent can a multi-agent AI system autonomously navigate corporate
  departmental workflows to plan, design and develop a digital product?
- What architectural bottlenecks emerge during the execution, and how do they
  impact product quality?

The project is MIT-licensed. Development happens on Codeberg, with mirrors on
GitHub and a personal server for visibility.

## 2. Current Documentation

Use these as the source of truth:

- `README.md` -- overview, quick start and workflow commands
- `docs/architecture.md` -- runtime layers, control flow and guardrails
- `docs/configuration.md` -- environment variables, Docker and proxy setup
- `docs/analytics.md` -- event model and exported CSV catalogue
- `src/matura/workflows/default/README.md` -- notes for the default workflow
- `src/matura/proxy/README.md` -- LiteLLM proxy setup

Prompts under `src/matura/prompts/` are runtime inputs, not ordinary project
documentation. Keep their instruction style and Jinja variables consistent when
editing them.

## 3. Repository Map

```text
.
├── README.md                      # Project overview and quick start
├── AGENTS.md                      # This file
├── docs/                          # Architecture, configuration and analytics
├── pyproject.toml                 # Package metadata, dependencies and Ruff config
├── Makefile                       # Init, test, clean, build and patch targets
├── uv.lock                        # Locked dependency graph
├── .env.example                   # Environment-variable template
├── analytics/
│   ├── render_summary.py          # Render an HTML report from exported CSVs
│   ├── summary_template.html.j2   # Jinja template for that report
├── src/matura/
│   ├── core/
│   │   ├── algonaut.py            # Agent wrapper, tools, registry and threads
│   │   ├── orchestrator.py        # FIFO task queue and agent-turn loop
│   │   ├── tasks.py               # Task records, statuses and queue events
│   │   └── setup.py               # Settings, path validation and logging
│   ├── analytics/
│   │   ├── events.py              # Event models and stable CSV schema
│   │   ├── recorder.py            # Append-only instrumentation API
│   │   ├── capability.py          # Pydantic AI lifecycle hooks
│   │   ├── aggregation.py         # Event-to-table projections
│   │   └── csv_export.py          # Atomic CSV export
│   ├── prompts/
│   │   ├── full/                  # Prompts for the simulated company
│   │   └── minimal/               # Prompts for the small example workflow
│   ├── proxy/                     # LiteLLM proxy Compose/config example
│   ├── patches/                   # Local patches applied by `make patch`
│   └── workflows/
│       ├── default/               # FinSim workflow, README and example briefs
│       ├── minimal.py             # CEO -> research lead single-question demo
│       ├── weather_api.py         # Weather/air-quality API benchmark
│       ├── tax_calculator/        # Tax benchmark, brief, fixtures and scaffold
│       └── tax_calc_v2/           # Second tax benchmark and its brief
├── tests/                         # unittest suite; model calls are mocked
└── writing/
    ├── paper/                     # Final Matura paper (Typst)
    ├── journal/                   # Chronological process journal (Typst)
    └── style.typ                  # Shared Typst style
```

Generated files such as `app.log`, `*.pdf`, `__pycache__/`, `sandbox/` and run
directories under `analytics/` are not documentation sources.

## 4. Setup and Commands

The project uses `uv` and requires Python 3.12 or newer; `.python-version`
currently pins Python 3.14.

```bash
make init                 # uv sync plus local dependency patches
source .venv/bin/activate
cp .env.example .env      # then fill in credentials and paths
make test                 # unittest discovery with analytics content disabled
```

The tests use standard-library `unittest` and mock all model calls. They do not
need API credentials or a running proxy. Run them with `make test` rather than a
bare `python -m unittest` when you want the Makefile's test environment
variables, especially `ANALYTICS_CAPTURE_CONTENT=false`.

Other useful targets:

```bash
make clean                # remove Python bytecode and __pycache__
make sandbox              # delete the sandbox directory
make post                 # move the latest log and render the HTML summary
make build-x86            # build or save an amd64 image
make build-arm            # build or save an arm64 image
```

## 5. Runtime Architecture

### Configuration

`matura.core.setup.Settings` reads environment variables and `.env` through
`pydantic-settings`. Important values:

- `LITELLM_API_KEY`, `LITELLM_API_BASE`
- `SYSTEM_PROMPT_BASE`, `SANDBOX_DIR`
- `MAX_REQUESTS_PER_RUN`, `MAX_ORCHESTRATOR_CYCLES`
- `ANALYTICS_ENABLED`, `ANALYTICS_OUTPUT_DIR`, `ANALYTICS_CAPTURE_CONTENT`,
  `ANALYTICS_MAX_PAYLOAD_CHARS`, `ANALYTICS_INCLUDE_EVENTS`
- `LOG_LEVEL`, `LOG_PATH`, `NTFY_URL`

The full reference is in `docs/configuration.md`. Paths are resolved when
settings are validated, and `-1` is the documented sentinel for "no limit" on
the two request/orchestration limits.

### Workflows

Workflows are modules under `src/matura/workflows/`. They construct agents and
an `AnalyticsRecorder` at import time. Most also expose a module-level
`orchestrator`; `minimal.py` creates its orchestrator only when run as a
script. Current entry points are:

```bash
uv run python -m matura.workflows.default.main
uv run python -m matura.workflows.minimal
uv run python -m matura.workflows.tax_calculator.main
uv run python -m matura.workflows.tax_calc_v2.main
uv run python -m matura.workflows.weather_api
```

The Docker image and Compose service default to
`matura.workflows.default.main`. Docker Compose accepts `MATURA_WORKFLOW` to
select another module.

### Core agent: `Algonaut`

`src/matura/core/algonaut.py` wraps Pydantic AI's `Agent`. Each `Algonaut` has:

- a role and team, producing an ID of the form `role@team`
- an `AlgonautSettings` with ordered model aliases, a prompt path or prompt
  text, Jinja arguments and loop-protection limits
- a rendered system prompt and optional Pydantic AI capabilities
- rolling `current_context` and `RunUsage` accounting
- an inbox and a registry view
- temporary `orchestrator` and `current_task_id` references during a turn

Model clients are lazily initialized and cached at class level: one shared
`LiteLLMProvider` and one `OpenAIChatModel` per alias.

`Algonaut.run_sync(prompt, ...)`:

1. Uses `current_context` unless an explicit `message_history` is supplied
2. Ensures the system prompt is the first message
3. Injects the configured request limit
4. Tries model tiers from weakest to strongest, escalating on
   `UnexpectedModelBehavior`
5. Stores `result.all_messages()` back into `current_context`
6. Optionally resets to the cheapest tier after success

Only `UnexpectedModelBehavior` is caught for escalation. Other exceptions
propagate to the orchestrator.

### Built-in tools

Methods decorated with `@mark_as_tool` are registered automatically. The core
tools are:

- `index_algonauts(all=False)` -- list visible agents; leaders can see other
  leaders, and every agent sees its own ID
- `send_mail(message)` -- send an email-like message into a shared thread
- `check_inbox(truncate_limit=150)` -- list threads and message previews
- `load_thread(thread_id)` -- return a thread transcript as a tool result
- `unload_thread(thread_id)` -- replace a loaded transcript with a placeholder
- `delegate_task(assignee_id, description)` -- create and enqueue a child task
- `complete_task(summary)` -- mark the task done and notify the parent
- `environment_information()` -- return local date, time and weekday

`Registry`, `Inbox`, `Thread` and `Message` implement communication. All agents
share process-level registry and thread state; there is no persistence.

### Loop protection and request limits

Independent safeguards:

- `tool_streak_limit`: rejects identical consecutive tool calls
- `tool_total_limit`: rejects identical calls with any spacing
- `tool_call_budget`: caps all tool calls in a model-tier attempt
- duplicate-delegation guard: rejects the same assignee and description
- delegation-depth guard: rejects a delegation that would reach `max_depth`
- `WrapUpNearRequestLimit`: warns near `MAX_REQUESTS_PER_RUN` and keeps only
  `complete_task` when one request remains

Guardrails raise `ModelRetry` or `GuardrailViolation` so the model can recover.
If retries are exhausted, Pydantic AI raises `UnexpectedModelBehavior`, which
triggers model escalation.

### Orchestrator

`src/matura/core/orchestrator.py` runs a synchronous FIFO loop:

1. `init(assignee_id, description)` creates the root task and queues it
2. `run()` pops task events until the queue empties or `max_events` is reached
3. Each turn attaches the orchestrator and task ID, loads the task thread as
   model history and calls `Algonaut.run_sync()` with a reason-specific prompt
4. Delegation adds a child task and queues its first turn
5. A terminal child queues a `CHILD_DONE` or `CHILD_FAILED` turn for its parent
6. The root task is returned; it is `DONE` only if `complete_task` was called

There is no `wait`, sleep or polling tool. Delegation ends the current turn.

### Analytics

`AnalyticsRecorder` stores append-only events. An `AnalyticsCapability` uses
Pydantic AI lifecycle hooks to observe model requests and tool calls.
Aggregation projects the event stream into tables, and `CsvExporter` writes
them atomically. Analytics is observational: recorder failures must never
change task state, model escalation, retries or return values.

When analytics is enabled, the orchestrator exports automatically after a run
finishes or raises. See `docs/analytics.md` for the output files and schema. Set
`ANALYTICS_CAPTURE_CONTENT=false` unless prompt/message/tool content is safe to
store in plaintext.

## 6. Tests and Important Gotchas

The suite lives in `tests/` and covers agent tools, history handling, loop
protection, request limits, task orchestration and analytics. Run `make test`
before finishing a change.

- `Algonaut`, `Registry`, `Inbox` and `Thread` use class-level shared state.
  Tests must reset `Registry.registry`, `Inbox.all_threads` and
  `Thread.next_thread_id` between cases. Avoid parallel tests without isolation.
- `current_context` is overwritten with `result.all_messages()` after each run.
  Mutating it inside a tool during the run is not visible to Pydantic AI's
  in-flight copy. Tools should return text; `unload_thread` is the deliberate
  exception that edits an existing tool-result entry.
- A tool's `ModelRetry` is not a failed task. The model can recover in the same
  turn; only a `None` result without `complete_task` marks a task failed.
- Exceptions other than escalation-caught `UnexpectedModelBehavior` can abort
  the whole orchestration run.
- The orchestrator can stop with non-terminal tasks at `max_events`. Callers
  must inspect the returned root task's status.
- The CEO is in team `ceo` while leads are in other teams, so `index_algonauts`
  may need `all=True`. Visibility and `send_mail` recipient resolution differ.
- `sandbox/` is the coding agents' writable workspace. `make sandbox` deletes
  it; do not place source or user data there.
- Prompts and workflows are loaded at import time. Configure
  `SYSTEM_PROMPT_BASE` and `SANDBOX_DIR` before importing a workflow module.
- Full inference runs are slow and potentially costly. Prefer unit tests and
  mocks unless the task explicitly requires a live run.
- Generated analytics exports are data artifacts, not source. Edit the recorder,
  aggregation or renderer instead of hand-editing `analytics/`.
- Do not expose `.env` secrets or commit generated logs, caches, PDFs or run
  exports.

## 7. Coding Conventions

- Keep the deterministic task/orchestration layer separate from probabilistic
  model behaviour
- Preserve tool call/result pairing and the `current_context` semantics when
  changing history handling
- Keep the synchronous design unless explicitly asked otherwise; concurrency is
  deliberately out of scope
- Follow existing typed Python style, 120-character lines, Ruff rules E/F/I,
  Pydantic models for structured data and `unittest`
- Use single backticks for code names in docstrings, matching the existing
  documentation style
- Add comments only for non-obvious control flow, invariants or safety limits;
  keep each comment to one line and do not end it with a period
- Add or update unit tests for behavioural changes; mock `Agent.run_sync`
  instead of making live calls

## 8. Suggested Workflow

1. Read this file, run `git status`, then read the files directly relevant to
   the request
2. For core changes, start with `core/algonaut.py`, `core/orchestrator.py`,
   `core/tasks.py` and the matching tests
3. For analytics changes, follow an event from `capability.py` through
   `recorder.py`, `aggregation.py` and `csv_export.py`
4. Make the smallest coherent change and keep documentation in sync with code
5. Run `make test`; if a live run is genuinely needed, use a minimal workflow
   and a small request budget
6. Summarise changed files, verification steps and any remaining risks
