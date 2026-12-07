"""Typed analytics events, row models and the stable CSV schema.

The recorder stores one append-only stream of `AnalyticsEvent` objects.
Every specialised table is a projection of that stream. Keeping the event
stream canonical makes it possible to verify the summaries independently and
to add new analyses later without changing the instrumentation points.

This file was written by AI and corrected by a human.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: str = "1.0"

# Dynamic payload rows use `object` values because each event has a different shape
type AnalyticsPayload = dict[str, object]
type AnalyticsRow = dict[str, object]

# The CSV contract is ordered; append columns only in a future schema version
EVENT_COLUMNS: list[str] = [
    "event_id",
    "run_id",
    "timestamp_utc",
    "event_type",
    "turn_id",
    "task_id",
    "agent_id",
    "schema_version",
    "payload_json",
]

REQUEST_COLUMNS: list[str] = [
    "run_id",
    "turn_id",
    "task_id",
    "agent_id",
    "role",
    "team",
    "request_id",
    "request_index_in_turn",
    "model_name",
    "model_attempt",
    "started_at_utc",
    "finished_at_utc",
    "duration_ms",
    "success",
    "error_type",
    "error_message",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "finish_reason",
    "provider_name",
    "context_message_count",
    "context_char_count",
    "response_message_count",
    "response_part_count",
]

TOOL_CALL_COLUMNS: list[str] = [
    "run_id",
    "turn_id",
    "task_id",
    "agent_id",
    "role",
    "team",
    "tool_call_id",
    "tool_name",
    "tool_attempt_index",
    "started_at_utc",
    "finished_at_utc",
    "duration_ms",
    "success",
    "failure_stage",
    "error_type",
    "error_message",
    "retry_number",
    "max_retries",
    "args_json",
    "args_hash",
    "args_char_count",
    "result_type",
    "result_char_count",
    "result_preview",
    "guardrail_type",
    "model_name",
    "request_step",
]

GUARDRAIL_COLUMNS: list[str] = [
    "event_id",
    "run_id",
    "timestamp_utc",
    "event_type",
    "turn_id",
    "task_id",
    "agent_id",
    "schema_version",
    "guardrail_type",
    "severity",
    "action_taken",
    "tool_name",
    "tool_args_hash",
    "limit_name",
    "threshold",
    "observed",
    "requests_left",
    "warn_at",
    "existing_task_id",
    "existing_task_status",
    "model_name",
    "message",
]

TURN_COLUMNS: list[str] = [
    "run_id",
    "turn_id",
    "task_id",
    "agent_id",
    "role",
    "team",
    "reason",
    "started_at_utc",
    "finished_at_utc",
    "duration_ms",
    "task_status_before",
    "task_status_after",
    "outcome",
    "model_index_start",
    "model_index_end",
    "models_used",
    "requests",
    "request_failures",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "tool_calls_attempted",
    "tool_calls_succeeded",
    "tool_calls_failed",
    "guardrail_events",
    "request_limit_hit",
    "model_escalated",
    "context_messages_start",
    "context_messages_end",
    "context_char_count_start",
    "context_char_count_end",
    "plain_text_output",
    "complete_task_called",
    "load_thread_calls",
    "unload_thread_calls",
]

TASK_COLUMNS: list[str] = [
    "task_id",
    "parent_id",
    "assignee_id",
    "depth",
    "status",
    "description_length",
    "thread_id",
    "created_at_utc",
    "first_started_at_utc",
    "finished_at_utc",
    "queue_wait_ms",
    "execution_duration_ms",
    "total_duration_ms",
    "num_child_tasks",
    "num_children_done",
    "num_children_failed",
    "result_length",
    "guardrail_events",
    "requests",
    "tool_calls",
    "failed_tool_calls",
    "tokens",
    "cost",
]

MESSAGE_COLUMNS: list[str] = [
    "message_index",
    "thread_id",
    "sender_id",
    "recipient_id",
    "timestamp_utc",
    "subject_length",
    "subject",
    "content_length",
    "content",
    "same_team",
    "cross_team",
    "message_category",
    "run_id",
    "turn_id",
    "task_id",
    "agent_id",
]

THREAD_COLUMNS: list[str] = [
    "thread_id",
    "participants",
    "message_count",
    "first_message_at_utc",
    "last_message_at_utc",
    "duration_ms",
    "cross_team",
    "linked_task_ids",
    "total_content_length",
    "run_id",
]

CONTEXT_COLUMNS: list[str] = [
    "run_id",
    "turn_id",
    "task_id",
    "agent_id",
    "timestamp_utc",
    "operation",
    "thread_id",
    "message_count",
    "char_count",
    "load_thread_calls",
    "unload_thread_calls",
    "chars_added",
    "chars_removed",
    "estimated_tokens_removed",
    "tool_calls_before",
    "tool_calls_after",
    "request_step",
]

RUN_SUMMARY_COLUMNS: list[str] = [
    "run_id",
    "workflow_name",
    "started_at_utc",
    "finished_at_utc",
    "duration_ms",
    "root_task_status",
    "root_result_length",
    "stop_reason",
    "max_events_reached",
    "total_tasks",
    "tasks_pending",
    "tasks_in_progress",
    "tasks_done",
    "tasks_failed",
    "max_depth_reached",
    "total_requests",
    "request_failures",
    "authoritative_requests",
    "total_tool_calls",
    "tool_calls_succeeded",
    "tool_calls_failed",
    "distinct_tools",
    "guardrail_events_total",
    "near_request_limit_warnings",
    "request_limit_hits",
    "model_escalations",
    "messages_total",
    "threads_total",
    "cross_team_ratio",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "avg_request_latency_ms",
    "avg_tool_latency_ms",
    "avg_turn_duration_ms",
    "requests_per_completed_task",
    "tokens_per_completed_task",
    "tool_calls_per_completed_task",
]

AGENT_SUMMARY_COLUMNS: list[str] = [
    "agent_id",
    "role",
    "team",
    "turns",
    "tasks_assigned",
    "tasks_done",
    "tasks_failed",
    "requests",
    "request_failures",
    "request_failure_rate",
    "tool_calls_attempted",
    "tool_calls_succeeded",
    "tool_calls_failed",
    "tool_success_rate",
    "tool_failure_rate",
    "distinct_tools_attempted",
    "distinct_tools_succeeded",
    "guardrail_events_total",
    "near_request_limit_warnings",
    "request_limit_hits",
    "model_escalations",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "avg_request_latency_ms",
    "avg_turn_duration_ms",
    "messages_sent",
    "messages_received",
    "cross_team_messages",
    "threads_participated",
    "load_thread_calls",
    "unload_thread_calls",
    "requests_per_completed_task",
    "tool_calls_per_completed_task",
    "tokens_per_completed_task",
]

TEAM_SUMMARY_COLUMNS: list[str] = [
    "team",
    "agents",
    "turns",
    "tasks_assigned",
    "tasks_done",
    "tasks_failed",
    "requests",
    "request_failures",
    "tool_calls_attempted",
    "tool_calls_succeeded",
    "tool_calls_failed",
    "distinct_tools",
    "guardrail_events_total",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "messages_sent",
    "cross_team_messages",
    "cross_team_ratio",
]

MODEL_SUMMARY_COLUMNS: list[str] = [
    "model_name",
    "requests",
    "request_failures",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "total_tokens",
    "cost",
    "avg_request_latency_ms",
    "tool_calls_attempted",
    "tool_calls_succeeded",
    "tool_calls_failed",
    "guardrail_events_total",
    "model_escalations",
    "request_limit_hits",
]

MANIFEST_COLUMNS: list[str] = [
    "schema_version",
    "run_id",
    "workflow_name",
    "started_at_utc",
    "finished_at_utc",
    "analytics_created_at_utc",
    "git_commit",
    "python_version",
    "max_requests_per_run",
    "max_depth",
    "max_events",
    "capture_content",
    "table_list",
]

GUARDRAIL_TYPES: list[str] = [
    "TOOL_CALL_BUDGET_EXCEEDED",
    "REPEATED_TOOL_STREAK",
    "REPEATED_TOOL_TOTAL",
    "DUPLICATE_DELEGATION",
    "MAX_DELEGATION_DEPTH",
    "INVALID_ASSIGNEE",
    "NEAR_REQUEST_LIMIT_WARNING",
    "REQUEST_LIMIT_TOOLS_REMOVED",
    "REQUEST_LIMIT_EXCEEDED",
    "MODEL_ESCALATION",
    "MODEL_ESCALATION_EXHAUSTED",
    "TOOL_VALIDATION_FAILED",
    "AGENT_RUN_ERROR",
]

GUARDRAIL_COUNT_COLUMNS: list[str] = [
    "guardrail_" + guardrail_type.lower() for guardrail_type in GUARDRAIL_TYPES
]

# Add the per-type counters to the summary schemas at a fixed position
for _columns in (
    RUN_SUMMARY_COLUMNS,
    AGENT_SUMMARY_COLUMNS,
    TEAM_SUMMARY_COLUMNS,
    MODEL_SUMMARY_COLUMNS,
):
    _insert_at = _columns.index("guardrail_events_total") + 1
    for _index, _column in enumerate(GUARDRAIL_COUNT_COLUMNS):
        _columns.insert(_insert_at + _index, _column)

# All output files; per-agent projection files are generated separately
TABLE_FILES: dict[str, list[str]] = {
    "manifest.csv": MANIFEST_COLUMNS,
    "events.csv": EVENT_COLUMNS,
    "run_summary.csv": RUN_SUMMARY_COLUMNS,
    "agent_summary.csv": AGENT_SUMMARY_COLUMNS,
    "team_summary.csv": TEAM_SUMMARY_COLUMNS,
    "model_summary.csv": MODEL_SUMMARY_COLUMNS,
    "turns.csv": TURN_COLUMNS,
    "tasks.csv": TASK_COLUMNS,
    "requests.csv": REQUEST_COLUMNS,
    "tool_calls.csv": TOOL_CALL_COLUMNS,
    "guardrail_events.csv": GUARDRAIL_COLUMNS,
    "messages.csv": MESSAGE_COLUMNS,
    "threads.csv": THREAD_COLUMNS,
    "context.csv": CONTEXT_COLUMNS,
}


@dataclass
class AnalyticsTurnContext:
    """Binding attached to an agent while one orchestration turn is running."""

    turn_id: int
    task_id: int | None = None
    agent_id: str = ""
    role: str = ""
    team: str = ""
    reason: str = ""


class EventType(str, Enum):
    """Stable machine-readable event names."""

    RUN_STARTED = "run_started"
    RUN_FINISHED = "run_finished"
    RUN_ERROR = "run_error"
    AGENT_REGISTERED = "agent_registered"
    TURN_STARTED = "turn_started"
    TURN_FINISHED = "turn_finished"
    TASK_CREATED = "task_created"
    TASK_FINISHED = "task_finished"
    REQUEST_STARTED = "request_started"
    REQUEST_FINISHED = "request_finished"
    MODEL_ATTEMPT = "model_attempt"
    TOOL_CALL_STARTED = "tool_call_started"
    TOOL_CALL_FINISHED = "tool_call_finished"
    TOOL_CALL = "tool_call"
    GUARDRAIL = "guardrail"
    MESSAGE_SENT = "message_sent"
    THREAD_CREATED = "thread_created"
    CONTEXT = "context"


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""

    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp including milliseconds."""

    return format_timestamp(utc_now())


def format_timestamp(value: datetime | str | None) -> str:
    """Format a datetime as an ISO-8601 UTC string with millisecond precision."""

    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def parse_timestamp(value: str | datetime | None) -> datetime | None:
    """Parse one of the timestamps emitted by this package (best effort)."""

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def duration_ms(
    started_at_utc: str | datetime | None, finished_at_utc: str | datetime | None
) -> float | None:
    """Return a wall-clock duration in milliseconds, if both endpoints exist."""

    started = parse_timestamp(started_at_utc)
    finished = parse_timestamp(finished_at_utc)
    if started is None or finished is None:
        return None
    # Millisecond rounding avoids binary-float artifacts in events and CSV
    return round(max(0.0, (finished - started).total_seconds() * 1000.0), 3)


def compact_json(value: object) -> str:
    """Serialize a nested value as compact JSON, tolerating unknown objects."""

    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        return json.dumps(str(value), ensure_ascii=False)


def safe_truncate(value: object, limit: int | None, *, enabled: bool = True) -> str:
    """Return a string bounded by `limit` characters.

    When content capture is disabled, callers should not pass the body at all;
    this helper is still deliberately harmless and deterministic.
    """

    if value is None:
        return ""
    text = value if isinstance(value, str) else compact_json(value)
    if not enabled:
        return ""
    if limit is not None and limit >= 0 and len(text) > limit:
        return text[:limit]
    return text


def text_length(value: object) -> int:
    """Best-effort character length of a string or arbitrary value."""

    if value is None:
        return 0
    if isinstance(value, str):
        return len(value)
    try:
        return len(compact_json(value))
    except (TypeError, ValueError):
        return len(str(value))


def sha256_text(value: object) -> str:
    """Return a stable SHA-256 hash of an arbitrary value's JSON form."""

    digest = hashlib.sha256()
    if isinstance(value, bytes):
        digest.update(value)
    else:
        digest.update(compact_json(value).encode("utf-8"))
    return digest.hexdigest()


def normalise_tool_args(args: object) -> str:
    """Return a deterministic representation of tool arguments for hashing."""

    try:
        return compact_json(args)
    except (TypeError, ValueError):
        return repr(args)


class AnalyticsEvent(BaseModel):
    """One row in the canonical append-only analytics event stream."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    event_id: int
    run_id: str
    timestamp_utc: str
    event_type: str
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    schema_version: str = SCHEMA_VERSION
    payload: AnalyticsPayload = Field(default_factory=dict)

    @property
    def payload_json(self) -> str:
        """Serialize event-specific fields for the CSV event stream."""
        return compact_json(self.payload)

    def as_event_row(self) -> AnalyticsRow:
        """Flatten this event into the canonical events table row."""
        return {
            "event_id": self.event_id,
            "run_id": self.run_id,
            "timestamp_utc": self.timestamp_utc,
            "event_type": self.event_type,
            "turn_id": self.turn_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "schema_version": self.schema_version,
            "payload_json": self.payload_json,
        }


class _RowModel(BaseModel):
    """Base row model that tolerates unknown future fields."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")


class RequestRecord(_RowModel):
    """One model request attempt and its usage metadata."""

    run_id: str = ""
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    role: str = ""
    team: str = ""
    request_id: str = ""
    request_index_in_turn: int = 0
    model_name: str = ""
    model_attempt: int | None = None
    started_at_utc: str = ""
    finished_at_utc: str = ""
    duration_ms: float | None = None
    success: bool = True
    error_type: str = ""
    error_message: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    input_audio_tokens: int = 0
    output_audio_tokens: int = 0
    total_tokens: int = 0
    cost: str = ""
    finish_reason: str = ""
    provider_name: str = ""
    context_message_count: int = 0
    context_char_count: int = 0
    response_message_count: int = 0
    response_part_count: int = 0


class ToolCallRecord(_RowModel):
    """One tool attempt, including validation, retry and guardrail metadata."""

    run_id: str = ""
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    role: str = ""
    team: str = ""
    tool_call_id: str = ""
    tool_name: str = ""
    tool_attempt_index: int = 0
    started_at_utc: str = ""
    finished_at_utc: str = ""
    duration_ms: float | None = None
    success: bool = False
    failure_stage: str = ""
    error_type: str = ""
    error_message: str = ""
    retry_number: int | None = None
    max_retries: int | None = None
    args_json: str = ""
    args_hash: str = ""
    args_char_count: int = 0
    result_type: str = ""
    result_char_count: int = 0
    result_preview: str = ""
    guardrail_type: str = ""
    model_name: str = ""
    request_step: int | None = None
    tool_kind: str = "function"


class GuardrailRecord(_RowModel):
    """One limit violation, warning or model-escalation event."""

    event_id: int = 0
    run_id: str = ""
    timestamp_utc: str = ""
    event_type: str = EventType.GUARDRAIL.value
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    schema_version: str = SCHEMA_VERSION
    guardrail_type: str = ""
    severity: str = "warning"
    action_taken: str = "retry"
    tool_name: str = ""
    tool_args_hash: str = ""
    limit_name: str = ""
    threshold: int | float | None = None
    observed: int | float | None = None
    requests_left: int | None = None
    warn_at: int | None = None
    existing_task_id: int | None = None
    existing_task_status: str = ""
    model_name: str = ""
    message: str = ""
    payload_json: str = ""


class TurnRecord(_RowModel):
    """One agent turn with context and outcome counters."""

    run_id: str = ""
    turn_id: int = 0
    task_id: int | None = None
    agent_id: str | None = None
    role: str = ""
    team: str = ""
    reason: str = ""
    started_at_utc: str = ""
    finished_at_utc: str = ""
    duration_ms: float | None = None
    task_status_before: str = ""
    task_status_after: str = ""
    outcome: str = ""
    model_index_start: int = 0
    model_index_end: int = 0
    models_used: str = ""
    requests: int = 0
    request_failures: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    total_tokens: int = 0
    cost: str = ""
    tool_calls_attempted: int = 0
    tool_calls_succeeded: int = 0
    tool_calls_failed: int = 0
    guardrail_events: int = 0
    request_limit_hit: bool = False
    model_escalated: bool = False
    context_messages_start: int = 0
    context_messages_end: int = 0
    context_char_count_start: int = 0
    context_char_count_end: int = 0
    plain_text_output: bool = False
    complete_task_called: bool = False
    load_thread_calls: int = 0
    unload_thread_calls: int = 0


class TaskRecord(_RowModel):
    """One task and its queue, execution and child-task totals."""

    task_id: int = 0
    parent_id: int | None = None
    assignee_id: str = ""
    depth: int = 0
    status: str = "pending"
    description_length: int = 0
    thread_id: int | None = None
    created_at_utc: str = ""
    first_started_at_utc: str = ""
    finished_at_utc: str = ""
    queue_wait_ms: float | None = None
    execution_duration_ms: float | None = None
    total_duration_ms: float | None = None
    num_child_tasks: int = 0
    num_children_done: int = 0
    num_children_failed: int = 0
    result_length: int = 0
    guardrail_events: int = 0
    requests: int = 0
    tool_calls: int = 0
    failed_tool_calls: int = 0
    tokens: int = 0
    cost: str = ""


class MessageRecord(_RowModel):
    """One email-like message exchanged by agents."""

    message_index: int = 0
    thread_id: int | None = None
    sender_id: str = ""
    recipient_id: str = ""
    timestamp_utc: str = ""
    subject_length: int = 0
    subject: str = ""
    content_length: int = 0
    content: str = ""
    same_team: bool | None = None
    cross_team: bool | None = None
    message_category: str = "general"
    run_id: str = ""
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None


class ThreadRecord(_RowModel):
    """One conversation thread and its participant summary."""

    thread_id: int = 0
    participants: str = ""
    message_count: int = 0
    first_message_at_utc: str = ""
    last_message_at_utc: str = ""
    duration_ms: float | None = None
    cross_team: bool = False
    linked_task_ids: str = ""
    total_content_length: int = 0
    run_id: str = ""


class ContextRecord(_RowModel):
    """One context load or unload operation."""

    run_id: str = ""
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    timestamp_utc: str = ""
    operation: str = ""
    thread_id: int | None = None
    message_count: int = 0
    char_count: int = 0
    load_thread_calls: int = 0
    unload_thread_calls: int = 0
    chars_added: int = 0
    chars_removed: int = 0
    estimated_tokens_removed: int = 0
    tool_calls_before: int = 0
    tool_calls_after: int = 0
    request_step: int | None = None


class RunRecord(_RowModel):
    """Run identity, duration, stop reason and root result metadata."""

    run_id: str = ""
    workflow_name: str = ""
    started_at_utc: str = ""
    finished_at_utc: str = ""
    duration_ms: float | None = None
    root_task_status: str = ""
    root_result_length: int = 0
    stop_reason: str = ""
    max_events_reached: bool = False


class ModelAttemptRecord(_RowModel):
    """One model-tier attempt and its token usage."""

    run_id: str = ""
    turn_id: int | None = None
    task_id: int | None = None
    agent_id: str | None = None
    model_name: str = ""
    model_attempt: int = 0
    started_at_utc: str = ""
    finished_at_utc: str = ""
    duration_ms: float | None = None
    success: bool = True
    error_type: str = ""
    error_message: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    total_tokens: int = 0
    cost: str = ""
    requests: int = 0


class AgentRecord(_RowModel):
    """Static identity data for one registered agent."""

    agent_id: str = ""
    role: str = ""
    team: str = ""
    description: str = ""
    registered_at_utc: str = ""


__all__ = [
    "SCHEMA_VERSION",
    "AnalyticsPayload",
    "AnalyticsRow",
    "AnalyticsEvent",
    "AnalyticsTurnContext",
    "EventType",
    "RequestRecord",
    "ToolCallRecord",
    "GuardrailRecord",
    "TurnRecord",
    "TaskRecord",
    "MessageRecord",
    "ThreadRecord",
    "ContextRecord",
    "RunRecord",
    "ModelAttemptRecord",
    "AgentRecord",
    "utc_now",
    "utc_now_iso",
    "format_timestamp",
    "parse_timestamp",
    "duration_ms",
    "compact_json",
    "safe_truncate",
    "text_length",
    "sha256_text",
    "normalise_tool_args",
    "GUARDRAIL_TYPES",
    "GUARDRAIL_COUNT_COLUMNS",
    "TABLE_FILES",
    "EVENT_COLUMNS",
    "REQUEST_COLUMNS",
    "TOOL_CALL_COLUMNS",
    "GUARDRAIL_COLUMNS",
    "TURN_COLUMNS",
    "TASK_COLUMNS",
    "MESSAGE_COLUMNS",
    "THREAD_COLUMNS",
    "CONTEXT_COLUMNS",
    "RUN_SUMMARY_COLUMNS",
    "AGENT_SUMMARY_COLUMNS",
    "TEAM_SUMMARY_COLUMNS",
    "MODEL_SUMMARY_COLUMNS",
    "MANIFEST_COLUMNS",
]
