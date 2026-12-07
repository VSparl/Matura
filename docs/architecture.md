# Architecture

Algonaut is a synchronous, single-process multi-agent system. Its deterministic
task and communication layer stays in Python; language model behaviour is
implemented using Pydantic AI and a LiteLLM-compatible endpoint.

## Runtime layers

| Layer | Location | Responsibility |
| --- | --- | --- |
| [Settings and logging](./configuration.md) | `src/matura/core/setup.py` | Read environment variables, validate paths and configure the shared logger |
| Task model | `src/matura/core/tasks.py` | Represent tasks, statuses and queue events |
| Agent runtime | `src/matura/core/algonaut.py` | Wrap Pydantic AI agents, register tools, manage context and communicate |
| Orchestrator | `src/matura/core/orchestrator.py` | Run the FIFO task queue and connect child results to parent turns |
| [Analytics](./analytics.md) | `src/matura/analytics/` | Observe runs and project the event stream into CSV tables |
| Workflows | `src/matura/workflows/` | Compose agents, prompts and an initial task for a concrete run |
| Prompts | `src/matura/prompts/` | Role-specific system prompts rendered as Jinja templates |

## The synthetic company

Every agent has a role and a team, producing an ID such as `coder@dev` or
`ceo@ceo`. The full workflow composes three levels:

```text
ceo@ceo
  -> lead@dev
       -> coder@dev
       -> reviewer@dev
       -> designer@dev
  -> lead@research
       -> analyst@research
       -> researcher@research
```

The CEO receives the root task, delegates work to team leads and reviews their
results. Leads break their assigned work into child tasks and coordinate
workers. Workers can complete a task directly or delegate further within the
configured depth limit.

## One orchestration run

1. A workflow creates a shared `AnalyticsRecorder`, constructs its agents and
   calls `Orchestrator.init(assignee_id, description)`
2. `init` creates the root `Task` and appends a `NEW_TASK` event to the queue
3. `Orchestrator.run()` pops events from the front of the queue until it is
   empty or `MAX_ORCHESTRATOR_CYCLES` is reached
4. For each event, `_run_agent_turn` marks the task `IN_PROGRESS`, attaches the
   orchestrator and task ID to the assignee, builds message history from the
   task's thread and calls `Algonaut.run_sync()` with a reason-specific prompt
5. The model may call tools. `delegate_task` creates a child task, sends the
   task description through the mail system and queues a child turn.
   `complete_task` marks the task `DONE`, stores its summary and notifies the
   parent's assignee
6. When a child task finishes, a `CHILD_DONE` or `CHILD_FAILED` event is
   queued for its parent. The parent then reads the result and either delegates
   follow-up work or completes its own task
7. The root task is returned. Its status is `DONE` only when the CEO explicitly
   called `complete_task`

There is no wait or polling tool. Delegation ends the current turn, and the next
turn begins after the child has produced a result.

## Agent turns and model escalation

`Algonaut.run_sync()` keeps a rolling `current_context` per agent. When called by
the orchestrator, it receives an explicit message history from the task thread
instead and stores the resulting messages back into `current_context`.

Each agent is configured with an ordered list of model names from weakest to
strongest. Pydantic AI runs the first tier; an `UnexpectedModelBehavior`
escalates to the next tier. Other exceptions propagate to the orchestrator. The
model tier can be reset to the cheapest option after a successful run when
`reset_after_escalation=True` is supplied.

The system prompt is always inserted as the first message. Prompt files are
resolved relative to `SYSTEM_PROMPT_BASE` and rendered as Jinja templates with
the workflow's `jinja_args`.

## Tools and communication

Tools are plain methods decorated with `@mark_as_tool`. `register_tools` scans
the instance and registers each one with Pydantic AI. The core custom tools are:

| Tool | Purpose |
| --- | --- |
| `index_algonauts` | List agents visible to the caller |
| `send_mail` | Send a message through the shared thread system |
| `check_inbox` | Summarise the caller's threads |
| `load_thread` | Add a complete thread transcript to the current context |
| `unload_thread` | Replace a loaded transcript with a short placeholder |
| `delegate_task` | Create and queue a child task for another agent |
| `complete_task` | Mark the current task done and report to the parent |
| `environment_information` | Return the current local date, time and weekday |

`Registry`, `Inbox`, `Thread` and `Message` implement the email-like
communication layer. All agents share process-level registry and thread state;
there is no database or persistence between processes.

## Limits and guardrails

Four independent safeguards prevent runaway turns:

- `tool_streak_limit` rejects identical consecutive tool calls
- `tool_total_limit` rejects repeated identical calls with any spacing
- `tool_call_budget` caps all tool calls in one agent attempt
- `WrapUpNearRequestLimit` warns the model near `MAX_REQUESTS_PER_RUN` and
  removes non-output tools when one request remains

`delegate_task` also rejects exact duplicate delegations and delegation beyond
`max_depth`. Violations are raised as `ModelRetry` or `GuardrailViolation`, which
lets the model recover inside the same turn when possible. Guardrail events are
recorded in analytics when instrumentation is enabled.

Analytics is observational only: recorder failures are logged and do not alter
task state, model escalation, retries, message history or return values.

## State and concurrency

The design is deliberately synchronous and single-threaded. Agents, tasks and
threads are in-memory objects for the duration of one process. The configured
sandbox directory is the only writable shared workspace for coding agents.
Parallel agent turns and persistence are out of scope for the current
implementation.
