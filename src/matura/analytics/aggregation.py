"""Derived analytics tables.

All summaries in this module are projections of the canonical event stream.
No instrumentation point writes a summary directly.

This file was written by AI and corrected by a human.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol, TypeGuard

from matura.analytics.events import (
    CONTEXT_COLUMNS,
    GUARDRAIL_COLUMNS,
    GUARDRAIL_COUNT_COLUMNS,
    GUARDRAIL_TYPES,
    MESSAGE_COLUMNS,
    REQUEST_COLUMNS,
    TASK_COLUMNS,
    THREAD_COLUMNS,
    TOOL_CALL_COLUMNS,
    TURN_COLUMNS,
    AgentRecord,
    AnalyticsEvent,
    AnalyticsRow,
    EventType,
    compact_json,
    duration_ms,
)

__all__ = ["AnalyticsAggregator"]


class RecorderLike(Protocol):
    """Read-only recorder surface needed to build aggregate tables."""

    events: list[AnalyticsEvent]
    agents: dict[str, AgentRecord]
    run_id: str
    output_dir: Path
    workflow_name: str
    started_at_utc: str
    finished_at_utc: str
    run_config: dict[str, object]
    analytics_created_at_utc: str
    capture_content: bool
    include_events: bool


def is_recorder(value: object) -> TypeGuard[RecorderLike]:
    """Return whether `value` exposes the recorder data used by the aggregator."""

    return hasattr(value, "events") and hasattr(value, "agents")


def _bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"true", "1", "yes", "y"}
    return bool(value)


def _int(value: object, default: int = 0) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, (str, bytes, bytearray, int, float)):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
    return default


def _float(value: object, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    if isinstance(value, (str, bytes, bytearray, int, float)):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
    return default


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _decimal_text(value: Decimal | None) -> str:
    return "" if value is None else format(value, "f")


def _number(value: object) -> int | float | None:
    """Preserve integral numbers as ints for clean CSV output."""

    parsed = _float(value)
    if parsed is None:
        return None
    return int(parsed) if parsed.is_integer() else parsed


def _rate(numerator: int | float, denominator: int | float) -> float:
    return 0.0 if not denominator else float(numerator) / float(denominator)


def _status_text(value: object) -> str:
    """Return an enum's value rather than its repr/class string."""

    if value is None:
        return ""
    return str(getattr(value, "value", value))


def _average(values: Iterable[object]) -> float | None:
    present = [parsed for value in values if (parsed := _float(value)) is not None]
    return None if not present else sum(present) / len(present)


def _duration_between(started_at: object, finished_at: object) -> float | None:
    started = started_at if isinstance(started_at, (str, datetime)) else None
    finished = finished_at if isinstance(finished_at, (str, datetime)) else None
    return duration_ms(started, finished)


def _json_list(value: object) -> list[str]:
    """Parse a list field emitted by the recorder, tolerating plain strings."""

    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value]
    try:
        parsed = json.loads(str(value))
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
        return [str(parsed)]
    except (json.JSONDecodeError, TypeError, ValueError):
        return [item.strip() for item in str(value).split(",") if item.strip()]


def _event_row(event: AnalyticsEvent) -> AnalyticsRow:
    row = dict(event.payload)
    _ = row.setdefault("event_id", event.event_id)
    _ = row.setdefault("run_id", event.run_id)
    _ = row.setdefault("timestamp_utc", event.timestamp_utc)
    _ = row.setdefault("event_type", event.event_type)
    _ = row.setdefault("turn_id", event.turn_id)
    _ = row.setdefault("task_id", event.task_id)
    _ = row.setdefault("agent_id", event.agent_id)
    _ = row.setdefault("schema_version", event.schema_version)
    return row


def _default_request_row() -> AnalyticsRow:
    return {column: None for column in REQUEST_COLUMNS}


def _default_tool_row() -> AnalyticsRow:
    return {column: None for column in TOOL_CALL_COLUMNS}


def _default_turn_row() -> AnalyticsRow:
    return {column: None for column in TURN_COLUMNS}


def _default_task_row() -> AnalyticsRow:
    return {column: None for column in TASK_COLUMNS}


def _default_message_row() -> AnalyticsRow:
    return {column: None for column in MESSAGE_COLUMNS}


def _default_thread_row() -> AnalyticsRow:
    return {column: None for column in THREAD_COLUMNS}


def _default_context_row() -> AnalyticsRow:
    return {column: None for column in CONTEXT_COLUMNS}


class AnalyticsAggregator:
    """Build every documented CSV table from one recorder or event stream."""

    def __init__(
        self,
        source: RecorderLike | Iterable[AnalyticsEvent] | None = None,
        *,
        events: Iterable[AnalyticsEvent] | None = None,
        recorder: RecorderLike | None = None,
    ) -> None:
        """Accept either a recorder, an event iterable, or an explicit event list."""
        if recorder is not None:
            self.recorder: RecorderLike | None = recorder
            self.events: list[AnalyticsEvent] = recorder.events
        elif is_recorder(source):
            self.recorder = source
            self.events = list(source.events)
        else:
            self.recorder = None
            if isinstance(source, Iterable):
                self.events = list(source)
            elif events is not None:
                self.events = list(events)
            else:
                self.events = []

    @classmethod
    def from_events(cls, events: Iterable[AnalyticsEvent]) -> AnalyticsAggregator:
        """Build an aggregator directly from canonical events."""
        return cls(events)

    # ------------------------------------------------------------------
    # Raw table projections
    # ------------------------------------------------------------------
    def request_rows(self) -> list[AnalyticsRow]:
        """Merge request start and finish events into one row per request."""
        # Start and finish events share a request ID, so later events enrich the row
        rows: dict[str, AnalyticsRow] = {}
        order: list[str] = []
        for event in self.events:
            if event.event_type not in {
                EventType.REQUEST_STARTED.value,
                EventType.REQUEST_FINISHED.value,
            }:
                continue
            payload = _event_row(event)
            request_id = str(payload.get("request_id") or f"event-{event.event_id}")
            if request_id not in rows:
                rows[request_id] = _default_request_row()
                order.append(request_id)
            row = rows[request_id]
            for key, value in payload.items():
                if key in row and value is not None:
                    row[key] = value
            for key in ("run_id", "turn_id", "task_id", "agent_id"):
                if row.get(key) is None and payload.get(key) is not None:
                    row[key] = payload[key]
            if row.get("role") in (None, "") and payload.get("role"):
                row["role"] = payload["role"]
            if row.get("team") in (None, "") and payload.get("team"):
                row["team"] = payload["team"]
        result: list[AnalyticsRow] = []
        for request_id in order:
            row = rows[request_id]
            row["request_id"] = request_id
            row["success"] = _bool(row.get("success"), default=True)
            row["input_tokens"] = _int(row.get("input_tokens"))
            row["output_tokens"] = _int(row.get("output_tokens"))
            row["cache_read_tokens"] = _int(row.get("cache_read_tokens"))
            row["cache_write_tokens"] = _int(row.get("cache_write_tokens"))
            row["input_audio_tokens"] = _int(row.get("input_audio_tokens"))
            row["output_audio_tokens"] = _int(row.get("output_audio_tokens"))
            if not row.get("total_tokens"):
                row["total_tokens"] = _int(row.get("input_tokens")) + _int(
                    row.get("output_tokens")
                )
            else:
                row["total_tokens"] = _int(row.get("total_tokens"))
            row["duration_ms"] = _float(
                row.get("duration_ms"),
                _duration_between(
                    row.get("started_at_utc"), row.get("finished_at_utc")
                ),
            )
            row["request_index_in_turn"] = _int(row.get("request_index_in_turn"))
            row["model_attempt"] = (
                None
                if row.get("model_attempt") in (None, "")
                else _int(row.get("model_attempt"))
            )
            for key in (
                "error_type",
                "error_message",
                "finish_reason",
                "provider_name",
                "model_name",
            ):
                if row.get(key) is None:
                    row[key] = ""
            for key in (
                "context_message_count",
                "context_char_count",
                "response_message_count",
                "response_part_count",
            ):
                row[key] = _int(row.get(key))
            result.append(row)
        return result

    def tool_call_rows(self) -> list[AnalyticsRow]:
        """Merge tool start and finish events into one row per attempt."""
        # A start event creates the attempt; a finish event adds its outcome
        rows: dict[str, AnalyticsRow] = {}
        order: list[str] = []
        for event in self.events:
            if event.event_type not in {
                EventType.TOOL_CALL_STARTED.value,
                EventType.TOOL_CALL_FINISHED.value,
                EventType.TOOL_CALL.value,
            }:
                continue
            payload = _event_row(event)
            tool_call_id = str(payload.get("tool_call_id") or f"event-{event.event_id}")
            if tool_call_id not in rows:
                rows[tool_call_id] = _default_tool_row()
                order.append(tool_call_id)
            row = rows[tool_call_id]
            for key, value in payload.items():
                if key in row and value is not None:
                    row[key] = value
            for key in ("run_id", "turn_id", "task_id", "agent_id"):
                if row.get(key) is None and payload.get(key) is not None:
                    row[key] = payload[key]
            if (
                event.event_type == EventType.TOOL_CALL_STARTED.value
                and row.get("success") is None
            ):
                row["success"] = False
        result: list[AnalyticsRow] = []
        for tool_call_id in order:
            row = rows[tool_call_id]
            row["tool_call_id"] = tool_call_id
            row["success"] = _bool(row.get("success"), default=False)
            row["tool_attempt_index"] = _int(row.get("tool_attempt_index"), default=1)
            row["duration_ms"] = _float(
                row.get("duration_ms"),
                _duration_between(
                    row.get("started_at_utc"), row.get("finished_at_utc")
                ),
            )
            for key in (
                "failure_stage",
                "error_type",
                "error_message",
                "guardrail_type",
                "tool_name",
            ):
                if row.get(key) is None:
                    row[key] = ""
            row["retry_number"] = (
                None
                if row.get("retry_number") in (None, "")
                else _int(row.get("retry_number"))
            )
            row["max_retries"] = (
                None
                if row.get("max_retries") in (None, "")
                else _int(row.get("max_retries"))
            )
            row["args_char_count"] = _int(row.get("args_char_count"))
            row["result_char_count"] = _int(row.get("result_char_count"))
            for key in (
                "args_json",
                "args_hash",
                "result_type",
                "result_preview",
                "model_name",
                "tool_kind",
            ):
                if row.get(key) is None:
                    row[key] = ""
            row["request_step"] = (
                None
                if row.get("request_step") in (None, "")
                else _int(row.get("request_step"))
            )
            result.append(row)
        return result

    def guardrail_rows(self) -> list[AnalyticsRow]:
        """Project guardrail events into the stable guardrail schema."""
        result: list[AnalyticsRow] = []
        for event in self.events:
            if event.event_type != EventType.GUARDRAIL.value:
                continue
            row = _default_guardrail_row()
            row.update(_event_row(event))
            row["event_id"] = event.event_id
            row["turn_id"] = event.turn_id
            row["task_id"] = event.task_id
            row["agent_id"] = event.agent_id
            row["schema_version"] = event.schema_version
            row["payload_json"] = event.payload_json
            row["guardrail_type"] = str(row.get("guardrail_type") or "")
            row["severity"] = str(row.get("severity") or "warning")
            row["action_taken"] = str(row.get("action_taken") or "retry")
            for key in (
                "tool_name",
                "tool_args_hash",
                "limit_name",
                "existing_task_status",
                "model_name",
                "message",
            ):
                if row.get(key) is None:
                    row[key] = ""
            for key in ("threshold", "observed"):
                if row.get(key) not in (None, ""):
                    row[key] = _number(row.get(key))
            for key in ("requests_left", "warn_at", "existing_task_id"):
                row[key] = None if row.get(key) in (None, "") else _int(row.get(key))
            result.append(row)
        return result

    def turn_rows(self) -> list[AnalyticsRow]:
        """Merge turn lifecycle events and attach per-turn activity totals."""
        # Turn events are later enriched with nested request, tool and context rows
        rows: dict[int, AnalyticsRow] = {}
        order: list[int] = []
        for event in self.events:
            if event.event_type not in {
                EventType.TURN_STARTED.value,
                EventType.TURN_FINISHED.value,
            }:
                continue
            if event.turn_id is None:
                continue
            turn_id = int(event.turn_id)
            if turn_id not in rows:
                rows[turn_id] = _default_turn_row()
                rows[turn_id]["turn_id"] = turn_id
                order.append(turn_id)
            row = rows[turn_id]
            for key, value in _event_row(event).items():
                if key in row and value is not None:
                    row[key] = value
            for key in ("run_id", "task_id", "agent_id"):
                if row.get(key) is None and getattr(event, key, None) is not None:
                    row[key] = getattr(event, key)
        requests_by_turn: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.request_rows():
            if row.get("turn_id") is not None:
                requests_by_turn[_int(row.get("turn_id"))].append(row)
        tools_by_turn: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.tool_call_rows():
            if row.get("turn_id") is not None:
                tools_by_turn[_int(row.get("turn_id"))].append(row)
        guardrails_by_turn: dict[int, int] = defaultdict(int)
        for row in self.guardrail_rows():
            if row.get("turn_id") is not None:
                guardrails_by_turn[_int(row.get("turn_id"))] += 1
        contexts_by_turn: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.context_rows():
            if row.get("turn_id") is not None:
                contexts_by_turn[_int(row.get("turn_id"))].append(row)

        result: list[AnalyticsRow] = []
        for turn_id in order:
            row = rows[turn_id]
            requests = requests_by_turn.get(turn_id, [])
            tools = tools_by_turn.get(turn_id, [])
            contexts = contexts_by_turn.get(turn_id, [])
            row["requests"] = len(requests)
            row["request_failures"] = sum(
                1 for item in requests if not _bool(item.get("success"), True)
            )
            row["tool_calls_attempted"] = len(tools)
            row["tool_calls_succeeded"] = sum(
                1 for item in tools if _bool(item.get("success"))
            )
            row["tool_calls_failed"] = sum(
                1 for item in tools if not _bool(item.get("success"))
            )
            row["guardrail_events"] = guardrails_by_turn.get(turn_id, 0)
            row["input_tokens"] = sum(
                _int(item.get("input_tokens")) for item in requests
            )
            row["output_tokens"] = sum(
                _int(item.get("output_tokens")) for item in requests
            )
            row["cache_read_tokens"] = sum(
                _int(item.get("cache_read_tokens")) for item in requests
            )
            row["cache_write_tokens"] = sum(
                _int(item.get("cache_write_tokens")) for item in requests
            )
            row["total_tokens"] = sum(
                _int(item.get("total_tokens")) for item in requests
            )
            costs = [_decimal(item.get("cost")) for item in requests]
            costs = [cost for cost in costs if cost is not None]
            row["cost"] = _decimal_text(sum(costs, Decimal("0"))) if costs else ""
            models = sorted(
                {
                    str(item.get("model_name"))
                    for item in requests
                    if item.get("model_name")
                }
            )
            row["models_used"] = compact_json(models)
            row["duration_ms"] = _float(
                row.get("duration_ms"),
                _duration_between(
                    row.get("started_at_utc"), row.get("finished_at_utc")
                ),
            )
            row["model_index_start"] = _int(row.get("model_index_start"))
            row["model_index_end"] = _int(row.get("model_index_end"))
            row["request_limit_hit"] = _bool(row.get("request_limit_hit"))
            row["model_escalated"] = _bool(row.get("model_escalated"))
            row["plain_text_output"] = _bool(row.get("plain_text_output"))
            row["complete_task_called"] = _bool(row.get("complete_task_called")) or any(
                item.get("tool_name") == "complete_task" for item in tools
            )
            row["context_messages_start"] = _int(row.get("context_messages_start"))
            row["context_messages_end"] = _int(row.get("context_messages_end"))
            row["context_char_count_start"] = _int(row.get("context_char_count_start"))
            row["context_char_count_end"] = _int(row.get("context_char_count_end"))
            row["load_thread_calls"] = sum(
                1 for item in tools if item.get("tool_name") == "load_thread"
            )
            row["unload_thread_calls"] = sum(
                1 for item in tools if item.get("tool_name") == "unload_thread"
            )
            if not row["load_thread_calls"]:
                row["load_thread_calls"] = sum(
                    _int(item.get("load_thread_calls")) for item in contexts
                )
            if not row["unload_thread_calls"]:
                row["unload_thread_calls"] = sum(
                    _int(item.get("unload_thread_calls")) for item in contexts
                )
            for key in (
                "reason",
                "task_status_before",
                "task_status_after",
                "outcome",
                "role",
                "team",
                "agent_id",
            ):
                if row.get(key) is None:
                    row[key] = ""
            result.append(row)
        return result

    def task_rows(self) -> list[AnalyticsRow]:
        """Project the task tree and enrich it from turns, requests and tools."""
        # Created events define tree membership; finished events close each row
        rows: dict[int, AnalyticsRow] = {}
        order: list[int] = []
        created_events: dict[int, AnalyticsEvent] = {}
        for event in self.events:
            if event.event_type not in {
                EventType.TASK_CREATED.value,
                EventType.TASK_FINISHED.value,
            }:
                continue
            task_id = event.task_id
            if task_id is None:
                task_id = event.payload.get("task_id")
            if task_id is None:
                continue
            task_id = _int(task_id)
            if task_id not in rows:
                rows[task_id] = _default_task_row()
                rows[task_id]["task_id"] = task_id
                order.append(task_id)
            row = rows[task_id]
            if event.event_type == EventType.TASK_CREATED.value:
                created_events[task_id] = event
            for key, value in _event_row(event).items():
                if key in row and value is not None:
                    row[key] = value
            if event.event_type == EventType.TASK_CREATED.value:
                if row.get("created_at_utc") in (None, ""):
                    row["created_at_utc"] = event.timestamp_utc
                if row.get("status") in (None, ""):
                    row["status"] = "pending"
            else:
                row["finished_at_utc"] = event.timestamp_utc
                row["status"] = _status_text(
                    event.payload.get("status", row.get("status") or "")
                )
                row["result_length"] = _int(event.payload.get("result_length"))
        # Enrich tasks with turn, request, tool and guardrail data
        turns_by_task: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.turn_rows():
            if row.get("task_id") is not None:
                turns_by_task[_int(row.get("task_id"))].append(row)
        requests_by_task: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.request_rows():
            if row.get("task_id") is not None:
                requests_by_task[_int(row.get("task_id"))].append(row)
        tools_by_task: dict[int, list[AnalyticsRow]] = defaultdict(list)
        for row in self.tool_call_rows():
            if row.get("task_id") is not None:
                tools_by_task[_int(row.get("task_id"))].append(row)
        guardrails_by_task: dict[int, int] = defaultdict(int)
        for row in self.guardrail_rows():
            if row.get("task_id") is not None:
                guardrails_by_task[_int(row.get("task_id"))] += 1
        child_tasks: dict[int, list[int]] = defaultdict(list)
        for task_id, event in created_events.items():
            parent = event.payload.get("parent_id")
            if parent is not None:
                child_tasks[_int(parent)].append(task_id)
        result: list[AnalyticsRow] = []
        for task_id in order:
            row = rows[task_id]
            turns = turns_by_task.get(task_id, [])
            requests = requests_by_task.get(task_id, [])
            tools = tools_by_task.get(task_id, [])
            if turns:
                row["first_started_at_utc"] = min(
                    (
                        str(item["started_at_utc"])
                        for item in turns
                        if item.get("started_at_utc")
                    ),
                    default="",
                )
            row["queue_wait_ms"] = _float(
                _duration_between(
                    row.get("created_at_utc"), row.get("first_started_at_utc")
                ),
                0.0,
            )
            row["execution_duration_ms"] = sum(
                _float(item.get("duration_ms"), 0.0) or 0.0 for item in turns
            )
            row["total_duration_ms"] = _float(
                _duration_between(
                    row.get("created_at_utc"), row.get("finished_at_utc")
                ),
                row["execution_duration_ms"] or 0.0,
            )
            children = child_tasks.get(task_id, [])
            row["num_child_tasks"] = len(children)
            row["num_children_done"] = sum(
                1 for child in children if self._task_status(child) == "done"
            )
            row["num_children_failed"] = sum(
                1 for child in children if self._task_status(child) == "failed"
            )
            row["guardrail_events"] = guardrails_by_task.get(task_id, 0)
            row["requests"] = len(requests)
            row["tool_calls"] = len(tools)
            row["failed_tool_calls"] = sum(
                1 for item in tools if not _bool(item.get("success"))
            )
            row["tokens"] = sum(_int(item.get("total_tokens")) for item in requests)
            costs = [_decimal(item.get("cost")) for item in requests]
            costs = [cost for cost in costs if cost is not None]
            row["cost"] = _decimal_text(sum(costs, Decimal("0"))) if costs else ""
            row["depth"] = _int(row.get("depth"))
            row["description_length"] = _int(row.get("description_length"))
            row["result_length"] = _int(row.get("result_length"))
            row["parent_id"] = (
                None
                if row.get("parent_id") in (None, "")
                else _int(row.get("parent_id"))
            )
            row["thread_id"] = (
                None
                if row.get("thread_id") in (None, "")
                else _int(row.get("thread_id"))
            )
            row["status"] = _status_text(row.get("status"))
            if row.get("assignee_id") is None:
                row["assignee_id"] = ""
            result.append(row)
        return result

    def _task_status(self, task_id: int) -> str:
        """Resolve a task status without recursively building task rows."""

        status = ""
        for event in self.events:
            if event.task_id != task_id:
                continue
            if event.event_type == EventType.TASK_CREATED.value:
                status = _status_text(event.payload.get("status") or "pending")
            elif event.event_type == EventType.TASK_FINISHED.value:
                status = _status_text(event.payload.get("status") or status)
        return status

    def message_rows(self) -> list[AnalyticsRow]:
        """Project recorded mail messages into CSV rows."""
        result: list[AnalyticsRow] = []
        for event in self.events:
            if event.event_type != EventType.MESSAGE_SENT.value:
                continue
            row = _default_message_row()
            row.update(_event_row(event))
            row["message_index"] = _int(row.get("message_index"))
            row["thread_id"] = (
                None
                if row.get("thread_id") in (None, "")
                else _int(row.get("thread_id"))
            )
            row["subject_length"] = _int(row.get("subject_length"))
            row["content_length"] = _int(row.get("content_length"))
            row["same_team"] = (
                None if row.get("same_team") is None else _bool(row.get("same_team"))
            )
            row["cross_team"] = (
                None if row.get("cross_team") is None else _bool(row.get("cross_team"))
            )
            for key in (
                "sender_id",
                "recipient_id",
                "timestamp_utc",
                "subject",
                "content",
                "message_category",
            ):
                if row.get(key) is None:
                    row[key] = ""
            row["run_id"] = event.run_id
            row["turn_id"] = event.turn_id
            row["task_id"] = event.task_id
            row["agent_id"] = event.agent_id
            result.append(row)
        return result

    def thread_rows(self) -> list[AnalyticsRow]:
        """Aggregate message events into one row per conversation thread."""
        # Collect thread metadata first, then fold in each message event
        by_thread: dict[int, AnalyticsRow] = {}
        order: list[int] = []
        for event in self.events:
            if event.event_type not in {
                EventType.THREAD_CREATED.value,
                EventType.MESSAGE_SENT.value,
            }:
                continue
            payload = _event_row(event)
            thread_id = payload.get("thread_id")
            if thread_id is None:
                continue
            thread_id = _int(thread_id)
            if thread_id not in by_thread:
                by_thread[thread_id] = _default_thread_row()
                by_thread[thread_id]["thread_id"] = thread_id
                by_thread[thread_id]["participants"] = compact_json([])
                by_thread[thread_id]["message_count"] = 0
                by_thread[thread_id]["total_content_length"] = 0
                by_thread[thread_id]["cross_team"] = False
                by_thread[thread_id]["linked_task_ids"] = compact_json([])
                order.append(thread_id)
            row = by_thread[thread_id]
            if event.event_type == EventType.THREAD_CREATED.value:
                participants = payload.get("participants")
                if participants:
                    row["participants"] = participants
                row["cross_team"] = _bool(payload.get("cross_team"))
                if payload.get("linked_task_ids"):
                    row["linked_task_ids"] = payload.get("linked_task_ids")
            else:
                participants = set(_json_list(row.get("participants")))
                if payload.get("sender_id"):
                    participants.add(str(payload["sender_id"]))
                if payload.get("recipient_id"):
                    participants.add(str(payload["recipient_id"]))
                row["participants"] = compact_json(sorted(participants))
                row["message_count"] = _int(row.get("message_count")) + 1
                row["total_content_length"] = _int(
                    row.get("total_content_length")
                ) + _int(payload.get("content_length"))
                first = payload.get("timestamp_utc") or event.timestamp_utc
                if not row.get("first_message_at_utc") or str(first) < str(
                    row["first_message_at_utc"]
                ):
                    row["first_message_at_utc"] = first
                if not row.get("last_message_at_utc") or str(first) > str(
                    row["last_message_at_utc"]
                ):
                    row["last_message_at_utc"] = first
                row["cross_team"] = _bool(row.get("cross_team")) or _bool(
                    payload.get("cross_team")
                )
                linked = set(_json_list(row.get("linked_task_ids")))
                linked.update(_json_list(payload.get("linked_task_ids")))
                # Fall back to the subject when content capture is enabled
                subject = str(payload.get("subject") or "")
                if subject.startswith("Task #"):
                    try:
                        linked.add(subject.split("#", 1)[1].split()[0])
                    except (IndexError, ValueError):
                        pass
                row["linked_task_ids"] = compact_json(sorted(linked))
            row["run_id"] = event.run_id
        for row in by_thread.values():
            row["duration_ms"] = _float(
                _duration_between(
                    row.get("first_message_at_utc"), row.get("last_message_at_utc")
                ),
                0.0,
            )
        return [by_thread[thread_id] for thread_id in order]

    def context_rows(self) -> list[AnalyticsRow]:
        """Project context load and unload events into CSV rows."""
        # Context operations are already complete events, so each becomes one row
        result: list[AnalyticsRow] = []
        for event in self.events:
            if event.event_type != EventType.CONTEXT.value:
                continue
            row = _default_context_row()
            row.update(_event_row(event))
            row["run_id"] = event.run_id
            row["turn_id"] = event.turn_id
            row["task_id"] = event.task_id
            row["agent_id"] = event.agent_id
            row["timestamp_utc"] = event.timestamp_utc
            row["thread_id"] = (
                None
                if row.get("thread_id") in (None, "")
                else _int(row.get("thread_id"))
            )
            row["request_step"] = (
                None
                if row.get("request_step") in (None, "")
                else _int(row.get("request_step"))
            )
            for key in (
                "message_count",
                "char_count",
                "load_thread_calls",
                "unload_thread_calls",
                "chars_added",
                "chars_removed",
                "estimated_tokens_removed",
                "tool_calls_before",
                "tool_calls_after",
            ):
                row[key] = _int(row.get(key))
            for key in ("operation",):
                if row.get(key) is None:
                    row[key] = ""
            result.append(row)
        return result

    # ------------------------------------------------------------------
    # Summary projections
    # ------------------------------------------------------------------
    def _guardrail_counts(self, rows: Iterable[AnalyticsRow]) -> dict[str, int]:
        """Count guardrail events by their stable machine-readable type."""
        counts = {guardrail_type: 0 for guardrail_type in GUARDRAIL_TYPES}
        for row in rows:
            guardrail_type = str(row.get("guardrail_type") or "")
            counts[guardrail_type] = counts.get(guardrail_type, 0) + 1
        return counts

    def _agent_ids(self) -> list[str]:
        """Return every agent ID found in agents, events and messages."""
        ids: set[str] = set()
        if self.recorder is not None:
            ids.update(self.recorder.agents)
        for event in self.events:
            if event.agent_id:
                ids.add(event.agent_id)
            payload = event.payload
            if payload.get("assignee_id"):
                ids.add(str(payload["assignee_id"]))
            if payload.get("sender_id"):
                ids.add(str(payload["sender_id"]))
            if payload.get("recipient_id"):
                ids.add(str(payload["recipient_id"]))
        return sorted(ids)

    def _identity_for_agent(self, agent_id: str) -> tuple[str, str]:
        """Resolve an agent's role and team, falling back to the ID split."""
        if self.recorder is not None:
            agent = self.recorder.agents.get(agent_id)
            if agent is not None and (agent.role or agent.team):
                return agent.role, agent.team
        for event in self.events:
            if event.agent_id == agent_id:
                if event.payload.get("role") or event.payload.get("team"):
                    return str(event.payload.get("role") or ""), str(
                        event.payload.get("team") or ""
                    )
        if "@" in agent_id:
            role, team = agent_id.split("@", 1)
            return role, team
        return "", ""

    def agent_summary(self) -> list[AnalyticsRow]:
        """Build per-agent activity, usage and communication summaries."""
        requests = self.request_rows()
        tools = self.tool_call_rows()
        guardrails = self.guardrail_rows()
        turns = self.turn_rows()
        tasks = self.task_rows()
        messages = self.message_rows()
        contexts = self.context_rows()
        result: list[AnalyticsRow] = []
        for agent_id in self._agent_ids():
            role, team = self._identity_for_agent(agent_id)
            agent_requests = [
                row for row in requests if row.get("agent_id") == agent_id
            ]
            agent_tools = [row for row in tools if row.get("agent_id") == agent_id]
            agent_guardrails = [
                row for row in guardrails if row.get("agent_id") == agent_id
            ]
            agent_turns = [row for row in turns if row.get("agent_id") == agent_id]
            agent_tasks = [row for row in tasks if row.get("assignee_id") == agent_id]
            agent_contexts = [
                row for row in contexts if row.get("agent_id") == agent_id
            ]
            tasks_assigned = len(agent_tasks)
            tasks_done = sum(1 for row in agent_tasks if row.get("status") == "done")
            tasks_failed = sum(
                1 for row in agent_tasks if row.get("status") == "failed"
            )
            sent = [row for row in messages if row.get("sender_id") == agent_id]
            received = [row for row in messages if row.get("recipient_id") == agent_id]
            participating_threads = {
                _int(row.get("thread_id"))
                for row in messages
                if row.get("thread_id") is not None
                and agent_id in (row.get("sender_id"), row.get("recipient_id"))
            }
            guardrail_counts = self._guardrail_counts(agent_guardrails)
            input_tokens = sum(_int(row.get("input_tokens")) for row in agent_requests)
            output_tokens = sum(
                _int(row.get("output_tokens")) for row in agent_requests
            )
            cache_read = sum(
                _int(row.get("cache_read_tokens")) for row in agent_requests
            )
            cache_write = sum(
                _int(row.get("cache_write_tokens")) for row in agent_requests
            )
            total_tokens = sum(_int(row.get("total_tokens")) for row in agent_requests)
            costs = [_decimal(row.get("cost")) for row in agent_requests]
            costs = [cost for cost in costs if cost is not None]
            completed = max(tasks_done, 1)
            row: AnalyticsRow = {
                "agent_id": agent_id,
                "role": role,
                "team": team,
                "turns": len(agent_turns),
                "tasks_assigned": tasks_assigned,
                "tasks_done": tasks_done,
                "tasks_failed": tasks_failed,
                "requests": len(agent_requests),
                "request_failures": sum(
                    1 for item in agent_requests if not _bool(item.get("success"), True)
                ),
                "request_failure_rate": _rate(
                    sum(
                        1
                        for item in agent_requests
                        if not _bool(item.get("success"), True)
                    ),
                    len(agent_requests),
                ),
                "tool_calls_attempted": len(agent_tools),
                "tool_calls_succeeded": sum(
                    1 for item in agent_tools if _bool(item.get("success"))
                ),
                "tool_calls_failed": sum(
                    1 for item in agent_tools if not _bool(item.get("success"))
                ),
                "guardrail_events_total": len(agent_guardrails),
                **{
                    column: guardrail_counts.get(guardrail_type, 0)
                    for guardrail_type, column in zip(
                        GUARDRAIL_TYPES, GUARDRAIL_COUNT_COLUMNS
                    )
                },
                "near_request_limit_warnings": guardrail_counts.get(
                    "NEAR_REQUEST_LIMIT_WARNING", 0
                ),
                "request_limit_hits": guardrail_counts.get("REQUEST_LIMIT_EXCEEDED", 0),
                "model_escalations": guardrail_counts.get("MODEL_ESCALATION", 0),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_read_tokens": cache_read,
                "cache_write_tokens": cache_write,
                "total_tokens": total_tokens,
                "cost": _decimal_text(sum(costs, Decimal("0"))) if costs else "",
                "avg_request_latency_ms": _average(
                    item.get("duration_ms") for item in agent_requests
                ),
                "avg_turn_duration_ms": _average(
                    item.get("duration_ms") for item in agent_turns
                ),
                "messages_sent": len(sent),
                "messages_received": len(received),
                "cross_team_messages": sum(
                    1 for item in sent + received if _bool(item.get("cross_team"))
                ),
                "threads_participated": len(participating_threads),
                "load_thread_calls": (
                    sum(
                        1
                        for item in agent_tools
                        if item.get("tool_name") == "load_thread"
                    )
                    or sum(
                        _int(item.get("load_thread_calls")) for item in agent_contexts
                    )
                ),
                "unload_thread_calls": (
                    sum(
                        1
                        for item in agent_tools
                        if item.get("tool_name") == "unload_thread"
                    )
                    or sum(
                        _int(item.get("unload_thread_calls")) for item in agent_contexts
                    )
                ),
                "requests_per_completed_task": _rate(len(agent_requests), completed),
                "tool_calls_per_completed_task": _rate(len(agent_tools), completed),
                "tokens_per_completed_task": _rate(total_tokens, completed),
            }
            row["tool_success_rate"] = _rate(
                _int(row.get("tool_calls_succeeded")),
                _int(row.get("tool_calls_attempted")),
            )
            row["tool_failure_rate"] = _rate(
                _int(row.get("tool_calls_failed")),
                _int(row.get("tool_calls_attempted")),
            )
            row["distinct_tools_attempted"] = len(
                {
                    str(item.get("tool_name"))
                    for item in agent_tools
                    if item.get("tool_name")
                }
            )
            row["distinct_tools_succeeded"] = len(
                {
                    str(item.get("tool_name"))
                    for item in agent_tools
                    if item.get("tool_name") and _bool(item.get("success"))
                }
            )
            result.append(row)
        return result

    def team_summary(self) -> list[AnalyticsRow]:
        """Aggregate agent summaries by team."""
        agents = self.agent_summary()
        by_team: dict[str, list[AnalyticsRow]] = defaultdict(list)
        for row in agents:
            by_team[str(row.get("team") or "")].append(row)
        tools = self.tool_call_rows()
        messages = self.message_rows()
        result: list[AnalyticsRow] = []
        for team, team_agents in sorted(by_team.items()):
            agent_ids = {str(row.get("agent_id")) for row in team_agents}
            team_tools = [row for row in tools if row.get("agent_id") in agent_ids]
            team_messages = [
                row
                for row in messages
                if row.get("sender_id") in agent_ids
                or row.get("recipient_id") in agent_ids
            ]
            sent = [row for row in messages if row.get("sender_id") in agent_ids]
            row: AnalyticsRow = {
                "team": team,
                "agents": len(team_agents),
                "turns": sum(_int(item.get("turns")) for item in team_agents),
                "tasks_assigned": sum(
                    _int(item.get("tasks_assigned")) for item in team_agents
                ),
                "tasks_done": sum(_int(item.get("tasks_done")) for item in team_agents),
                "tasks_failed": sum(
                    _int(item.get("tasks_failed")) for item in team_agents
                ),
                "requests": sum(_int(item.get("requests")) for item in team_agents),
                "request_failures": sum(
                    _int(item.get("request_failures")) for item in team_agents
                ),
                "tool_calls_attempted": sum(
                    _int(item.get("tool_calls_attempted")) for item in team_agents
                ),
                "tool_calls_succeeded": sum(
                    _int(item.get("tool_calls_succeeded")) for item in team_agents
                ),
                "tool_calls_failed": sum(
                    _int(item.get("tool_calls_failed")) for item in team_agents
                ),
                "distinct_tools": len(
                    {
                        item.get("tool_name")
                        for item in team_tools
                        if item.get("tool_name")
                    }
                ),
                "guardrail_events_total": sum(
                    _int(item.get("guardrail_events_total")) for item in team_agents
                ),
                "input_tokens": sum(
                    _int(item.get("input_tokens")) for item in team_agents
                ),
                "output_tokens": sum(
                    _int(item.get("output_tokens")) for item in team_agents
                ),
                "cache_read_tokens": sum(
                    _int(item.get("cache_read_tokens")) for item in team_agents
                ),
                "cache_write_tokens": sum(
                    _int(item.get("cache_write_tokens")) for item in team_agents
                ),
                "total_tokens": sum(
                    _int(item.get("total_tokens")) for item in team_agents
                ),
                "messages_sent": len(sent),
                "cross_team_messages": sum(
                    1 for item in sent if _bool(item.get("cross_team"))
                ),
            }
            costs = [_decimal(item.get("cost")) for item in team_agents]
            costs = [cost for cost in costs if cost is not None]
            row["cost"] = _decimal_text(sum(costs, Decimal("0"))) if costs else ""
            row["cross_team_ratio"] = _rate(
                _int(row.get("cross_team_messages")), len(team_messages)
            )
            # Per-type counters are useful in team/model views as well
            guardrail_counts = self._guardrail_counts(
                [
                    item
                    for item in self.guardrail_rows()
                    if item.get("agent_id") in agent_ids
                ]
            )
            for guardrail_type, column in zip(GUARDRAIL_TYPES, GUARDRAIL_COUNT_COLUMNS):
                row[column] = guardrail_counts.get(guardrail_type, 0)
            result.append(row)
        return result

    def model_summary(self) -> list[AnalyticsRow]:
        """Aggregate request and tool activity by model alias."""
        requests = self.request_rows()
        tools = self.tool_call_rows()
        guardrails = self.guardrail_rows()
        by_model: dict[str, list[AnalyticsRow]] = defaultdict(list)
        for row in requests:
            by_model[str(row.get("model_name") or "")].append(row)
        # Some failed escalation attempts appear only in model-attempt events
        for event in self.events:
            if event.event_type == EventType.MODEL_ATTEMPT.value:
                model_name = str(event.payload.get("model_name") or "")
                _ = by_model.setdefault(model_name, [])
        result: list[AnalyticsRow] = []
        for model_name, model_requests in sorted(by_model.items()):
            model_tools = [
                row for row in tools if str(row.get("model_name") or "") == model_name
            ]
            # Associate tools by model name when no request tool ID is available
            model_guardrails = [
                row
                for row in guardrails
                if str(row.get("model_name") or "") == model_name
            ]
            input_tokens = sum(_int(row.get("input_tokens")) for row in model_requests)
            output_tokens = sum(
                _int(row.get("output_tokens")) for row in model_requests
            )
            cache_read = sum(
                _int(row.get("cache_read_tokens")) for row in model_requests
            )
            cache_write = sum(
                _int(row.get("cache_write_tokens")) for row in model_requests
            )
            costs = [_decimal(row.get("cost")) for row in model_requests]
            costs = [cost for cost in costs if cost is not None]
            guardrail_counts = self._guardrail_counts(model_guardrails)
            row: AnalyticsRow = {
                "model_name": model_name,
                "requests": len(model_requests),
                "request_failures": sum(
                    1 for item in model_requests if not _bool(item.get("success"), True)
                ),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_read_tokens": cache_read,
                "cache_write_tokens": cache_write,
                "total_tokens": sum(
                    _int(item.get("total_tokens")) for item in model_requests
                ),
                "cost": _decimal_text(sum(costs, Decimal("0"))) if costs else "",
                "avg_request_latency_ms": _average(
                    item.get("duration_ms") for item in model_requests
                ),
                "tool_calls_attempted": len(model_tools),
                "tool_calls_succeeded": sum(
                    1 for item in model_tools if _bool(item.get("success"))
                ),
                "tool_calls_failed": sum(
                    1 for item in model_tools if not _bool(item.get("success"))
                ),
                "guardrail_events_total": len(model_guardrails),
                "model_escalations": guardrail_counts.get("MODEL_ESCALATION", 0),
                "request_limit_hits": guardrail_counts.get("REQUEST_LIMIT_EXCEEDED", 0),
            }
            for guardrail_type, column in zip(GUARDRAIL_TYPES, GUARDRAIL_COUNT_COLUMNS):
                row[column] = guardrail_counts.get(guardrail_type, 0)
            result.append(row)
        return result

    def run_summary(self) -> list[AnalyticsRow]:
        """Build the single-row run-level summary."""
        requests = self.request_rows()
        tools = self.tool_call_rows()
        guardrails = self.guardrail_rows()
        turns = self.turn_rows()
        tasks = self.task_rows()
        messages = self.message_rows()
        threads = self.thread_rows()
        start_event = next(
            (
                event
                for event in self.events
                if event.event_type == EventType.RUN_STARTED.value
            ),
            None,
        )
        finish_event = next(
            (
                event
                for event in reversed(self.events)
                if event.event_type == EventType.RUN_FINISHED.value
            ),
            None,
        )
        started_at = start_event.timestamp_utc if start_event else ""
        finished_at = finish_event.timestamp_utc if finish_event else ""
        workflow_name = str(
            (start_event.payload.get("workflow_name") if start_event else "") or ""
        )
        if not workflow_name and self.recorder is not None:
            workflow_name = self.recorder.workflow_name
        statuses = [str(row.get("status") or "") for row in tasks]
        completed = sum(1 for status in statuses if status == "done")
        guardrail_counts = self._guardrail_counts(guardrails)
        input_tokens = sum(_int(row.get("input_tokens")) for row in requests)
        output_tokens = sum(_int(row.get("output_tokens")) for row in requests)
        cache_read = sum(_int(row.get("cache_read_tokens")) for row in requests)
        cache_write = sum(_int(row.get("cache_write_tokens")) for row in requests)
        total_tokens = sum(_int(row.get("total_tokens")) for row in requests)
        costs = [_decimal(row.get("cost")) for row in requests]
        costs = [cost for cost in costs if cost is not None]
        authoritative_requests = sum(
            _int(event.payload.get("requests"))
            for event in self.events
            if event.event_type == EventType.MODEL_ATTEMPT.value
        )
        # Prefer the authoritative RunUsage request counter over request rows
        if authoritative_requests == 0:
            authoritative_requests = len(requests)
        row = {
            "run_id": (
                self.recorder.run_id
                if self.recorder is not None
                else (start_event.run_id if start_event else "")
            ),
            "workflow_name": workflow_name,
            "started_at_utc": started_at,
            "finished_at_utc": finished_at,
            "duration_ms": _float(_duration_between(started_at, finished_at), 0.0),
            "root_task_status": (
                finish_event.payload.get("root_task_status") if finish_event else ""
            ),
            "root_result_length": (
                _int(finish_event.payload.get("root_result_length"))
                if finish_event
                else 0
            ),
            "stop_reason": (
                finish_event.payload.get("stop_reason") if finish_event else ""
            ),
            "max_events_reached": (
                _bool(finish_event.payload.get("max_events_reached"))
                if finish_event
                else False
            ),
            "total_tasks": len(tasks),
            "tasks_pending": statuses.count("pending"),
            "tasks_in_progress": statuses.count("in_progress"),
            "tasks_done": completed,
            "tasks_failed": statuses.count("failed"),
            "max_depth_reached": max(
                (_int(task.get("depth")) for task in tasks), default=0
            ),
            "total_requests": len(requests),
            "request_failures": sum(
                1 for item in requests if not _bool(item.get("success"), True)
            ),
            "authoritative_requests": authoritative_requests,
            "total_tool_calls": len(tools),
            "tool_calls_succeeded": sum(
                1 for item in tools if _bool(item.get("success"))
            ),
            "tool_calls_failed": sum(
                1 for item in tools if not _bool(item.get("success"))
            ),
            "distinct_tools": len(
                {item.get("tool_name") for item in tools if item.get("tool_name")}
            ),
            "guardrail_events_total": len(guardrails),
            "near_request_limit_warnings": guardrail_counts.get(
                "NEAR_REQUEST_LIMIT_WARNING", 0
            ),
            "request_limit_hits": guardrail_counts.get("REQUEST_LIMIT_EXCEEDED", 0),
            "model_escalations": guardrail_counts.get("MODEL_ESCALATION", 0),
            "messages_total": len(messages),
            "threads_total": len(threads),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_tokens": cache_read,
            "cache_write_tokens": cache_write,
            "total_tokens": total_tokens,
            "cost": _decimal_text(sum(costs, Decimal("0"))) if costs else "",
            "avg_request_latency_ms": _average(
                item.get("duration_ms") for item in requests
            ),
            "avg_tool_latency_ms": _average(item.get("duration_ms") for item in tools),
            "avg_turn_duration_ms": _average(item.get("duration_ms") for item in turns),
        }
        row["cross_team_ratio"] = _rate(
            sum(1 for item in messages if _bool(item.get("cross_team"))), len(messages)
        )
        row["requests_per_completed_task"] = _rate(len(requests), max(completed, 1))
        row["tokens_per_completed_task"] = _rate(total_tokens, max(completed, 1))
        row["tool_calls_per_completed_task"] = _rate(len(tools), max(completed, 1))
        for guardrail_type, column in zip(GUARDRAIL_TYPES, GUARDRAIL_COUNT_COLUMNS):
            row[column] = guardrail_counts.get(guardrail_type, 0)
        return [row]

    def manifest(self) -> list[AnalyticsRow]:
        """Describe the schema, environment and configuration of one export."""
        import platform
        import subprocess
        from pathlib import Path

        from matura.analytics.events import SCHEMA_VERSION, utc_now_iso

        run_id = self.recorder.run_id if self.recorder is not None else ""
        workflow_name = self.recorder.workflow_name if self.recorder is not None else ""
        started = self.recorder.started_at_utc if self.recorder is not None else ""
        finished = self.recorder.finished_at_utc if self.recorder is not None else ""
        config = self.recorder.run_config if self.recorder is not None else {}
        try:
            git_commit = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=Path(__file__).resolve().parents[3],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            git_commit = ""
        if self.recorder is not None:
            if not self.recorder.analytics_created_at_utc:
                self.recorder.analytics_created_at_utc = utc_now_iso()
            analytics_created_at = self.recorder.analytics_created_at_utc
        else:
            analytics_created_at = utc_now_iso()
        row: AnalyticsRow = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "workflow_name": workflow_name,
            "started_at_utc": started,
            "finished_at_utc": finished,
            "analytics_created_at_utc": analytics_created_at,
            "git_commit": git_commit,
            "python_version": platform.python_version(),
            "max_requests_per_run": config.get("max_requests_per_run", ""),
            "max_depth": config.get("max_depth", ""),
            "max_events": config.get("max_events", ""),
            "capture_content": (
                self.recorder.capture_content if self.recorder is not None else False
            ),
            "table_list": compact_json(sorted(self.table_names())),
        }
        return [row]

    def table_names(self) -> list[str]:
        """Return the canonical output filenames."""
        return [
            "manifest.csv",
            "events.csv",
            "run_summary.csv",
            "agent_summary.csv",
            "team_summary.csv",
            "model_summary.csv",
            "turns.csv",
            "tasks.csv",
            "requests.csv",
            "tool_calls.csv",
            "guardrail_events.csv",
            "messages.csv",
            "threads.csv",
            "context.csv",
        ]

    def tables(self) -> dict[str, list[AnalyticsRow]]:
        """Return every canonical table keyed by output filename."""

        # from matura.analytics.events import EVENT_COLUMNS, compact_json

        events_rows = (
            [event.as_event_row() for event in self.events]
            if (self.recorder is None or self.recorder.include_events)
            else []
        )
        return {
            "manifest.csv": self.manifest(),
            "events.csv": events_rows,
            "run_summary.csv": self.run_summary(),
            "agent_summary.csv": self.agent_summary(),
            "team_summary.csv": self.team_summary(),
            "model_summary.csv": self.model_summary(),
            "turns.csv": self.turn_rows(),
            "tasks.csv": self.task_rows(),
            "requests.csv": self.request_rows(),
            "tool_calls.csv": self.tool_call_rows(),
            "guardrail_events.csv": self.guardrail_rows(),
            "messages.csv": self.message_rows(),
            "threads.csv": self.thread_rows(),
            "context.csv": self.context_rows(),
        }

    def run_summary_row(self) -> AnalyticsRow:
        """Return the run summary row or an empty mapping."""
        rows = self.run_summary()
        return rows[0] if rows else {}

    def agent_summary_by_id(self) -> dict[str, AnalyticsRow]:
        """Index agent summary rows by agent ID."""
        return {str(row.get("agent_id") or ""): row for row in self.agent_summary()}


def _default_guardrail_row() -> AnalyticsRow:
    return {column: None for column in GUARDRAIL_COLUMNS}
