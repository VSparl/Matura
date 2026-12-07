"""Append-only analytics recorder.

The recorder is deliberately independent of Pydantic AI and of the
orchestrator. Instrumentation points call small `record_*` methods and never
need to know anything about CSV output. All public methods are no-ops when
analytics is disabled.

This file was written by AI and corrected by a human.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator, Iterable, Sized
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypedDict

from matura.analytics.events import (
    SCHEMA_VERSION,
    AgentRecord,
    AnalyticsEvent,
    AnalyticsPayload,
    AnalyticsRow,
    EventType,
    GuardrailRecord,
    RunRecord,
    compact_json,
    duration_ms,
    format_timestamp,
    normalise_tool_args,
    safe_truncate,
    sha256_text,
    text_length,
    utc_now_iso,
)
from matura.core.setup import logger, settings

if TYPE_CHECKING:
    from matura.analytics.aggregation import AnalyticsAggregator


class _UnsetType:
    """Sentinel type used to distinguish an omitted context ID from `None`."""

    __slots__: tuple[str, ...] = ()


_UNSET = _UnsetType()


class UsageFields(TypedDict):
    """Normalised usage counters stored on request/model-attempt events."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    total_tokens: int
    cost: str
    requests: int


class TaskLike(Protocol):
    """Minimal task shape accepted by the recorder."""

    @property
    def id(self) -> int: ...

    @property
    def parent_id(self) -> int | None: ...

    @property
    def assignee_id(self) -> str: ...

    @property
    def description(self) -> str: ...

    @property
    def depth(self) -> int: ...

    @property
    def status(self) -> object: ...

    @property
    def thread_id(self) -> int | None: ...

    @property
    def result(self) -> str | None: ...


class MessageLike(Protocol):
    """Minimal message shape accepted by the recorder."""

    sender_id: str | None
    recipient_id: str
    subject: str
    content: str
    thread_id: int | None
    timestamp: datetime


class TurnContext(TypedDict, total=False):
    """Active turn metadata carried between capability hooks."""

    turn_id: int
    task_id: int | None
    agent_id: str | None
    role: str
    team: str
    model_name: str
    model_attempt: int | None


class EventContext(TypedDict):
    """Resolved identity fields attached to one event."""

    turn_id: int | None
    task_id: int | None
    agent_id: str | None
    role: str
    team: str


class ToolContext(TypedDict, total=False):
    """In-flight metadata for the currently executing tool call."""

    tool_call_id: str
    tool_name: str
    turn_id: int | None
    task_id: int | None
    agent_id: str | None
    role: str
    team: str
    model_name: str
    request_step: int | None
    guardrail_type: str
    guardrail_recorded: bool


def _get(value: object, name: str, default: object = None) -> object:
    try:
        return getattr(value, name)
    except (AttributeError, TypeError):
        return default


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (str, bytes, bytearray, int, float)):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    return None


def _int_value(value: object, default: int = 0) -> int:
    parsed = _optional_int(value)
    return default if parsed is None else parsed


def _optional_str(value: object) -> str | None:
    return None if value is None else str(value)


def _collection_length(value: object) -> int:
    return len(value) if isinstance(value, Sized) else 0


def _duration_between(started_at: object, finished_at: object) -> float | None:
    started = started_at if isinstance(started_at, (str, datetime)) else None
    finished = finished_at if isinstance(finished_at, (str, datetime)) else None
    return duration_ms(started, finished)


def _status_value(value: object) -> str:
    return str(getattr(value, "value", value) or "")


def _first_line(value: str) -> str:
    """Return one diagnostic line without leaking multiline payload excerpts."""

    for line in str(value or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def usage_fields(usage: object | None) -> UsageFields:
    """Extract text-relevant usage fields from a Pydantic AI usage object."""

    if usage is None:
        return {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "total_tokens": 0,
            "cost": "",
            "requests": 0,
        }

    total_tokens = _get(usage, "total_tokens", None)
    if total_tokens is None:
        total_tokens = _int_value(_get(usage, "input_tokens")) + _int_value(
            _get(usage, "output_tokens")
        )
    cost = _get(usage, "cost", None)
    return {
        "input_tokens": _int_value(_get(usage, "input_tokens")),
        "output_tokens": _int_value(_get(usage, "output_tokens")),
        "cache_read_tokens": _int_value(_get(usage, "cache_read_tokens")),
        "cache_write_tokens": _int_value(_get(usage, "cache_write_tokens")),
        "total_tokens": _int_value(total_tokens),
        "cost": "" if cost is None else str(cost),
        "requests": _int_value(_get(usage, "requests")),
    }


class AnalyticsRecorder:
    """Collect analytics events for exactly one workflow run.

    Parameters are intentionally explicit. If `enabled` is false every
    recording method becomes a no-op, including the automatic export path.
    """

    def __init__(
        self,
        run_id: str | None = None,
        *,
        workflow_name: str = "unknown",
        output_dir: str | Path | None = None,
        enabled: bool | None = None,
        capture_content: bool | None = None,
        max_payload_chars: int | None = None,
        include_events: bool | None = None,
        auto_export: bool = True,
    ) -> None:
        """Create a recorder and load analytics defaults from settings."""
        self.enabled: bool = (
            settings.ANALYTICS_ENABLED if enabled is None else bool(enabled)
        )
        self.run_id: str = run_id or uuid.uuid4().hex
        self.workflow_name: str = workflow_name
        base_dir = (
            settings.ANALYTICS_OUTPUT_DIR if output_dir is None else Path(output_dir)
        )
        self.output_dir: Path = Path(base_dir).expanduser()
        self.capture_content: bool = (
            settings.ANALYTICS_CAPTURE_CONTENT
            if capture_content is None
            else bool(capture_content)
        )
        self.max_payload_chars: int = (
            settings.ANALYTICS_MAX_PAYLOAD_CHARS
            if max_payload_chars is None
            else int(max_payload_chars)
        )
        self.include_events: bool = (
            settings.ANALYTICS_INCLUDE_EVENTS
            if include_events is None
            else bool(include_events)
        )
        self.auto_export: bool = bool(auto_export)

        self.events: list[AnalyticsEvent] = []
        self.agents: dict[str, AgentRecord] = {}
        self.run_record: RunRecord | None = None
        self.started_at_utc: str = ""
        self.finished_at_utc: str = ""
        self.run_config: AnalyticsPayload = {}
        self.active_turn: TurnContext | None = None

        self._next_event_id: int = 1
        self._next_turn_id: int = 1
        self._next_request_index: dict[int | None, int] = {}
        self._tool_attempt_indices: dict[tuple[int | None, str], int] = {}
        self._next_message_index: int = 1
        self._threads_created: set[int] = set()
        self._tool_context_stack: list[ToolContext] = []
        self._tool_context_by_id: dict[str, ToolContext] = {}
        self._closed_tasks: set[int] = set()
        self._export_path: Path | None = None
        self.analytics_created_at_utc: str = ""

    # ------------------------------------------------------------------
    # Context helpers
    # ------------------------------------------------------------------
    @property
    def logger(self) -> logging.Logger:
        """Logger used by instrumentation wrappers."""

        return logger

    def latest_tool_args_hash(self, tool_call_id: str) -> str:
        """Find the most recent argument hash for a tool-call ID."""
        for event in reversed(self.events):
            if event.payload.get("tool_call_id") == tool_call_id and event.payload.get(
                "args_hash"
            ):
                return str(event.payload["args_hash"])
        return ""

    @property
    def active_turn_id(self) -> int | None:
        """Return the ID of the turn currently attached to this recorder."""
        return (
            None
            if self.active_turn is None
            else _optional_int(self.active_turn.get("turn_id"))
        )

    @property
    def active_tool_call_id(self) -> str | None:
        """Return the top tool-call ID on the instrumentation stack."""
        if not self._tool_context_stack:
            return None
        return str(self._tool_context_stack[-1].get("tool_call_id") or "")

    def register_agent(
        self,
        agent_id: str,
        role: str = "",
        team: str = "",
        description: str = "",
    ) -> AgentRecord:
        """Remember an agent even if it never executes a turn."""

        record = AgentRecord(
            agent_id=agent_id,
            role=role,
            team=team,
            description=description,
            registered_at_utc=utc_now_iso(),
        )
        if not self.enabled:
            return record
        if agent_id not in self.agents:
            self.agents[agent_id] = record
            _ = self.record_event(
                EventType.AGENT_REGISTERED,
                agent_id=agent_id,
                role=role,
                team=team,
                description=description,
            )
        return record

    def _agent_identity(self, agent_id: str | None) -> tuple[str, str]:
        """Return an agent's role and team from the registered identity."""
        if agent_id is None:
            return "", ""
        agent = self.agents.get(agent_id)
        if agent is None:
            return "", ""
        return agent.role, agent.team

    def _resolve_context(
        self,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
    ) -> EventContext:
        """Merge explicit event context with the active turn fallback."""
        active: TurnContext = self.active_turn or {}
        resolved_turn_id = (
            active.get("turn_id") if isinstance(turn_id, _UnsetType) else turn_id
        )
        resolved_task_id = (
            active.get("task_id") if isinstance(task_id, _UnsetType) else task_id
        )
        resolved_agent_id = (
            active.get("agent_id") if isinstance(agent_id, _UnsetType) else agent_id
        )
        if role is None:
            role = (
                active.get("role")
                if resolved_agent_id == active.get("agent_id")
                else None
            )
        if team is None:
            team = (
                active.get("team")
                if resolved_agent_id == active.get("agent_id")
                else None
            )
        default_role, default_team = self._agent_identity(resolved_agent_id)
        return {
            "turn_id": None if resolved_turn_id is None else int(resolved_turn_id),
            "task_id": None if resolved_task_id is None else int(resolved_task_id),
            "agent_id": None if resolved_agent_id is None else str(resolved_agent_id),
            "role": role or default_role,
            "team": team or default_team,
        }

    def set_active_turn(self, turn_id: int | None) -> None:
        """Set the turn context used by hooks while an agent is executing."""

        if not self.enabled:
            return
        if turn_id is None:
            self.active_turn = None
            return
        for event in self.events:
            if (
                event.event_type == EventType.TURN_STARTED.value
                and event.turn_id == turn_id
            ):
                payload = event.payload
                self.active_turn = {
                    "turn_id": turn_id,
                    "task_id": event.task_id,
                    "agent_id": event.agent_id,
                    "role": str(payload.get("role") or ""),
                    "team": str(payload.get("team") or ""),
                    "model_name": str(payload.get("model_name") or ""),
                    "model_attempt": _optional_int(payload.get("model_attempt")),
                }
                return
        self.active_turn = {"turn_id": turn_id}

    def set_active_model(
        self, model_name: str | None, model_attempt: int | None = None
    ) -> None:
        """Update the model name and attempt stored on the active turn."""
        if self.active_turn is not None:
            self.active_turn["model_name"] = model_name or ""
            self.active_turn["model_attempt"] = model_attempt

    def begin_tool_context(
        self,
        tool_call_id: str,
        tool_name: str,
        *,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        model_name: str | None = None,
        request_step: int | None = None,
    ) -> ToolContext:
        """Push tool identity and context onto the instrumentation stacks."""
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id
        )
        entry: ToolContext = {
            "tool_call_id": tool_call_id,
            "tool_name": tool_name,
            "turn_id": context["turn_id"],
            "task_id": context["task_id"],
            "agent_id": context["agent_id"],
            "role": context["role"],
            "team": context["team"],
            "model_name": model_name or (self.active_turn or {}).get("model_name", ""),
            "request_step": request_step,
        }
        self._tool_context_stack.append(entry)
        self._tool_context_by_id[tool_call_id] = entry
        return entry

    def get_tool_context(self, tool_call_id: str | None) -> ToolContext | None:
        """Return in-flight metadata for a tool call."""
        if tool_call_id is None:
            return self._tool_context_stack[-1] if self._tool_context_stack else None
        return self._tool_context_by_id.get(tool_call_id)

    def mark_tool_guardrail(self, guardrail_type: str) -> None:
        """Annotate the currently executing tool call with a guardrail result."""

        context = self.get_tool_context(self.active_tool_call_id)
        if context is not None:
            context["guardrail_type"] = guardrail_type
            context["guardrail_recorded"] = True

    def end_tool_context(self, tool_call_id: str | None = None) -> None:
        """Pop a tool call from the instrumentation stacks."""
        if not self._tool_context_stack:
            return
        if tool_call_id is None:
            entry = self._tool_context_stack.pop()
            _ = self._tool_context_by_id.pop(str(entry.get("tool_call_id") or ""), None)
            return
        for index in range(len(self._tool_context_stack) - 1, -1, -1):
            if self._tool_context_stack[index].get("tool_call_id") == tool_call_id:
                entry = self._tool_context_stack.pop(index)
                _ = self._tool_context_by_id.pop(tool_call_id, None)
                return

    # ------------------------------------------------------------------
    # Event primitives and lifecycle
    # ------------------------------------------------------------------
    def record_event(
        self,
        event_type: EventType | str,
        *,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        timestamp_utc: str | None = None,
        event_payload: AnalyticsPayload | None = None,
        **fields: object,
    ) -> AnalyticsEvent | None:
        """Append one canonical event. Never raises into workflow code."""

        if not self.enabled:
            return None
        # Analytics must never abort workflow code, so every failure is swallowed
        try:
            # Keep the historical `payload=` keyword separate from forwarded fields
            legacy_payload = fields.pop("payload", None)
            if event_payload is None and isinstance(legacy_payload, dict):
                event_payload = {
                    str(key): value for key, value in legacy_payload.items()
                }
            context = self._resolve_context(
                turn_id=turn_id, task_id=task_id, agent_id=agent_id
            )
            event_payload = dict(event_payload or {})
            event_payload.update(
                {key: value for key, value in fields.items() if value is not None}
            )
            event = AnalyticsEvent(
                event_id=self._next_event_id,
                run_id=self.run_id,
                timestamp_utc=timestamp_utc or utc_now_iso(),
                event_type=(
                    event_type.value
                    if isinstance(event_type, EventType)
                    else str(event_type)
                ),
                turn_id=context["turn_id"],
                task_id=context["task_id"],
                agent_id=context["agent_id"],
                schema_version=SCHEMA_VERSION,
                payload=event_payload,
            )
            self._next_event_id += 1
            self.events.append(event)
            return event
        except Exception:
            logger.exception("Failed to record analytics event %s", event_type)
            return None

    def start_run(
        self,
        workflow_name: str | None = None,
        *,
        config: AnalyticsPayload | None = None,
        run_id: str | None = None,
        **kwargs: object,
    ) -> str:
        """Start a run once and record its initial configuration."""
        if not self.enabled:
            return self.run_id
        if self.run_record is not None:
            return self.run_id
        if run_id:
            self.run_id = run_id
        if workflow_name:
            self.workflow_name = workflow_name
        self.started_at_utc = utc_now_iso()
        self.run_config = dict(config or {})
        self.run_config.update(kwargs)
        self.run_record = RunRecord(
            run_id=self.run_id,
            workflow_name=self.workflow_name,
            started_at_utc=self.started_at_utc,
        )
        _ = self.record_event(
            EventType.RUN_STARTED,
            timestamp_utc=self.started_at_utc,
            workflow_name=self.workflow_name,
            started_at_utc=self.started_at_utc,
            config=self.run_config,
        )
        return self.run_id

    def finish_run(
        self,
        *,
        root_task_status: str = "",
        root_result_length: int = 0,
        stop_reason: str = "",
        max_events_reached: bool = False,
        **kwargs: object,
    ) -> RunRecord:
        """Finalise run-level status, duration and stop reason."""
        if self.run_record is None:
            _ = self.start_run()
        if not self.enabled:
            return self.run_record or RunRecord(
                run_id=self.run_id, workflow_name=self.workflow_name
            )
        self.finished_at_utc = utc_now_iso()
        assert self.run_record is not None
        self.run_record.finished_at_utc = self.finished_at_utc
        self.run_record.root_task_status = root_task_status
        self.run_record.root_result_length = root_result_length
        self.run_record.stop_reason = stop_reason
        self.run_record.max_events_reached = max_events_reached
        self.run_record.duration_ms = duration_ms(
            self.started_at_utc, self.finished_at_utc
        )
        _ = self.record_event(
            EventType.RUN_FINISHED,
            timestamp_utc=self.finished_at_utc,
            root_task_status=root_task_status,
            root_result_length=root_result_length,
            stop_reason=stop_reason,
            max_events_reached=max_events_reached,
            event_payload=kwargs,
        )
        return self.run_record

    def record_run_error(self, error: BaseException | str) -> None:
        """Record an exception that aborted an orchestration run."""
        if not self.enabled:
            return
        error_type = (
            type(error).__name__ if isinstance(error, BaseException) else "Error"
        )
        error_message = str(error)
        _ = self.record_event(
            EventType.RUN_ERROR,
            error_type=error_type,
            error_message=safe_truncate(
                error_message, self.max_payload_chars, enabled=self.capture_content
            ),
        )

    def start_turn(
        self,
        *,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        reason: str = "",
        model_index_start: int = 0,
        model_name: str = "",
        model_attempt: int | None = None,
        context_messages_start: int = 0,
        context_char_count_start: int = 0,
        task_status_before: str = "",
        event_payload: AnalyticsPayload | None = None,
        **extra: object,
    ) -> int:
        """Start a turn and make it the active analytics context"""
        if not self.enabled:
            return 0
        if self.run_record is None:
            _ = self.start_run()
        context = self._resolve_context(
            task_id=task_id, agent_id=agent_id, role=role, team=team
        )
        turn_id = self._next_turn_id
        self._next_turn_id += 1
        started = utc_now_iso()
        payload: AnalyticsPayload = {
            "role": context["role"],
            "team": context["team"],
            "reason": reason,
            "model_index_start": model_index_start,
            "model_name": model_name,
            "model_attempt": model_attempt,
            "context_messages_start": int(context_messages_start),
            "context_char_count_start": int(context_char_count_start),
            "task_status_before": task_status_before,
            "started_at_utc": started,
            **(event_payload or {}),
            **extra,
        }
        _ = self.record_event(
            EventType.TURN_STARTED,
            turn_id=turn_id,
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            event_payload=payload,
        )
        self.active_turn = {
            "turn_id": turn_id,
            "task_id": context["task_id"],
            "agent_id": context["agent_id"],
            "role": context["role"],
            "team": context["team"],
            "model_name": model_name,
            "model_attempt": model_attempt,
        }
        return turn_id

    def finish_turn(
        self,
        turn_id: int | None = None,
        *,
        outcome: str = "",
        task_status_after: str = "",
        model_index_end: int | None = None,
        context_messages_end: int | None = None,
        context_char_count_end: int | None = None,
        request_limit_hit: bool = False,
        model_escalated: bool = False,
        plain_text_output: bool = False,
        complete_task_called: bool = False,
        **extra: object,
    ) -> None:
        """Close a turn and record its outcome and context totals"""
        if not self.enabled:
            return
        if turn_id is None:
            turn_id = self.active_turn_id
        if turn_id is None:
            return
        finished = utc_now_iso()
        payload: AnalyticsPayload = {
            "finished_at_utc": finished,
            "duration_ms": _duration_between(
                next(
                    (
                        event.payload.get("started_at_utc")
                        for event in self.events
                        if event.event_type == EventType.TURN_STARTED.value
                        and event.turn_id == turn_id
                    ),
                    None,
                ),
                finished,
            ),
            "outcome": outcome,
            "task_status_after": task_status_after,
            "model_index_end": model_index_end,
            "context_messages_end": context_messages_end,
            "context_char_count_end": context_char_count_end,
            "request_limit_hit": request_limit_hit,
            "model_escalated": model_escalated,
            "plain_text_output": plain_text_output,
            "complete_task_called": complete_task_called,
            **extra,
        }
        context = self._resolve_context(turn_id=turn_id)
        _ = self.record_event(
            EventType.TURN_FINISHED,
            turn_id=turn_id,
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            event_payload=payload,
        )
        if self.active_turn_id == turn_id:
            self.active_turn = None

    @contextmanager
    def turn(
        self,
        *,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        reason: str = "",
        model_index_start: int = 0,
        model_name: str = "",
        model_attempt: int | None = None,
        context_messages_start: int = 0,
        context_char_count_start: int = 0,
        task_status_before: str = "",
        event_payload: AnalyticsPayload | None = None,
    ) -> Generator[int]:
        """Context manager that starts and finishes an analytics turn"""
        turn_id = self.start_turn(
            task_id=task_id,
            agent_id=agent_id,
            role=role,
            team=team,
            reason=reason,
            model_index_start=model_index_start,
            model_name=model_name,
            model_attempt=model_attempt,
            context_messages_start=context_messages_start,
            context_char_count_start=context_char_count_start,
            task_status_before=task_status_before,
            event_payload=event_payload,
        )
        try:
            yield turn_id
        finally:
            self.finish_turn(turn_id)

    # ------------------------------------------------------------------
    # Requests and model attempts
    # ------------------------------------------------------------------
    def _next_request_number(self, turn_id: int | None) -> int:
        current = self._next_request_index.get(turn_id, 0)
        self._next_request_index[turn_id] = current + 1
        return current + 1

    def start_request(
        self,
        *,
        request_id: str | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        model_name: str = "",
        model_attempt: int | None = None,
        context_message_count: int = 0,
        context_char_count: int = 0,
        started_at_utc: str | None = None,
        **extra: object,
    ) -> str:
        """Open a model-request record"""
        request_id = request_id or uuid.uuid4().hex
        if not self.enabled:
            return request_id
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id, role=role, team=team
        )
        # A request row is started here and completed when the model returns
        started = started_at_utc or utc_now_iso()
        request_index = self._next_request_number(context["turn_id"])
        _ = self.record_event(
            EventType.REQUEST_STARTED,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=started,
            request_id=request_id,
            request_index_in_turn=request_index,
            role=context["role"],
            team=context["team"],
            model_name=model_name or (self.active_turn or {}).get("model_name", ""),
            model_attempt=(
                model_attempt
                if model_attempt is not None
                else (self.active_turn or {}).get("model_attempt")
            ),
            context_message_count=int(context_message_count),
            context_char_count=int(context_char_count),
            started_at_utc=started,
            event_payload=extra,
        )
        return request_id

    def finish_request(
        self,
        request_id: str,
        *,
        success: bool = True,
        finished_at_utc: str | None = None,
        duration_ms_value: float | None = None,
        response: object = None,
        usage: object = None,
        error: BaseException | str | None = None,
        model_name: str | None = None,
        provider_name: str | None = None,
        finish_reason: str | None = None,
        response_message_count: int | None = None,
        response_part_count: int | None = None,
        context_message_count: int | None = None,
        context_char_count: int | None = None,
        **extra: object,
    ) -> None:
        """Close a model-request record with its response metadata"""
        if not self.enabled:
            return
        finished = finished_at_utc or utc_now_iso()
        usage_data = usage_fields(
            usage if usage is not None else _get(response, "usage", None)
        )
        start_event = next(
            (
                event
                for event in reversed(self.events)
                if event.event_type == EventType.REQUEST_STARTED.value
                and event.payload.get("request_id") == request_id
            ),
            None,
        )
        # Recover the start timestamp and usage fields from the matching start event
        started = start_event.payload.get("started_at_utc") if start_event else finished
        if response is not None:
            model_name = model_name or _optional_str(_get(response, "model_name"))
            provider_name = provider_name or _optional_str(
                _get(response, "provider_name")
            )
            finish_reason = finish_reason or _optional_str(
                _get(response, "finish_reason")
            )
            response_part_count = (
                _collection_length(_get(response, "parts"))
                if response_part_count is None
                else response_part_count
            )
            response_message_count = (
                1 if response_message_count is None else response_message_count
            )
        error_type = (
            type(error).__name__
            if isinstance(error, BaseException)
            else ("Error" if error else "")
        )
        error_message = str(error) if error is not None else ""
        payload: AnalyticsPayload = {
            **usage_data,
            "request_id": request_id,
            "success": bool(success),
            "finished_at_utc": finished,
            "duration_ms": (
                duration_ms_value
                if duration_ms_value is not None
                else _duration_between(started, finished)
            ),
            "error_type": error_type,
            "error_message": safe_truncate(
                error_message, self.max_payload_chars, enabled=self.capture_content
            ),
            "model_name": model_name or (self.active_turn or {}).get("model_name", ""),
            "model_attempt": (self.active_turn or {}).get("model_attempt"),
            "provider_name": provider_name or "",
            "finish_reason": "" if finish_reason is None else str(finish_reason),
            "response_message_count": int(response_message_count or 0),
            "response_part_count": int(response_part_count or 0),
            "context_message_count": int(context_message_count or 0),
            "context_char_count": int(context_char_count or 0),
            **extra,
        }
        # Role/team and request sequence come from the matching start event
        if start_event is not None:
            _ = payload.setdefault(
                "request_index_in_turn",
                start_event.payload.get("request_index_in_turn", 0),
            )
            _ = payload.setdefault("role", start_event.payload.get("role", ""))
            _ = payload.setdefault("team", start_event.payload.get("team", ""))
        _ = self.record_event(
            EventType.REQUEST_FINISHED,
            turn_id=start_event.turn_id if start_event else _UNSET,
            task_id=start_event.task_id if start_event else _UNSET,
            agent_id=start_event.agent_id if start_event else _UNSET,
            timestamp_utc=finished,
            event_payload=payload,
        )

    def record_request(
        self,
        *,
        request_id: str | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        model_name: str = "",
        model_attempt: int | None = None,
        started_at_utc: str | None = None,
        finished_at_utc: str | None = None,
        duration_ms_value: float | None = None,
        success: bool = True,
        error: BaseException | str | None = None,
        error_type: str = "",
        error_message: str = "",
        usage: object = None,
        response: object = None,
        request_usage: object = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cache_read_tokens: int | None = None,
        cache_write_tokens: int | None = None,
        total_tokens: int | None = None,
        cost: str | Decimal | None = None,
        finish_reason: str | None = None,
        provider_name: str | None = None,
        context_message_count: int = 0,
        context_char_count: int = 0,
        response_message_count: int = 0,
        response_part_count: int = 0,
        **extra: object,
    ) -> str:
        """Record one complete request attempt in a single call."""

        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id, role=role, team=team
        )
        request_id = request_id or uuid.uuid4().hex
        if not self.enabled:
            return request_id
        started = started_at_utc or util_now_fallback(finished_at_utc)
        finished = finished_at_utc or utc_now_iso()
        if response is not None:
            usage = usage if usage is not None else _get(response, "usage", None)
            model_name = model_name or str(_get(response, "model_name", "") or "")
            provider_name = provider_name or _optional_str(
                _get(response, "provider_name")
            )
            finish_reason = finish_reason or _optional_str(
                _get(response, "finish_reason")
            )
            if response_part_count == 0:
                response_part_count = _collection_length(_get(response, "parts"))
            if response_message_count == 0:
                response_message_count = 1
        if request_usage is not None and usage is None:
            usage = request_usage
        usage_data = usage_fields(usage)
        if input_tokens is not None:
            usage_data["input_tokens"] = int(input_tokens)
        if output_tokens is not None:
            usage_data["output_tokens"] = int(output_tokens)
        if cache_read_tokens is not None:
            usage_data["cache_read_tokens"] = int(cache_read_tokens)
        if cache_write_tokens is not None:
            usage_data["cache_write_tokens"] = int(cache_write_tokens)
        if total_tokens is not None:
            usage_data["total_tokens"] = int(total_tokens)
        elif input_tokens is not None or output_tokens is not None:
            usage_data["total_tokens"] = (
                usage_data["input_tokens"] + usage_data["output_tokens"]
            )
        if cost is not None:
            usage_data["cost"] = str(cost)
        if error_type == "" and isinstance(error, BaseException):
            error_type = type(error).__name__
        if error_message == "" and error is not None:
            error_message = str(error)
        request_index = self._next_request_number(context["turn_id"])
        _ = self.record_event(
            EventType.REQUEST_FINISHED,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=finished,
            request_id=request_id,
            request_index_in_turn=request_index,
            role=context["role"],
            team=context["team"],
            model_name=model_name or (self.active_turn or {}).get("model_name", ""),
            model_attempt=(
                model_attempt
                if model_attempt is not None
                else (self.active_turn or {}).get("model_attempt")
            ),
            started_at_utc=started,
            finished_at_utc=finished,
            duration_ms=(
                duration_ms_value
                if duration_ms_value is not None
                else _duration_between(started, finished)
            ),
            success=bool(success),
            error_type=error_type,
            error_message=safe_truncate(
                error_message, self.max_payload_chars, enabled=self.capture_content
            ),
            finish_reason="" if finish_reason is None else str(finish_reason),
            provider_name=provider_name or "",
            context_message_count=int(context_message_count),
            context_char_count=int(context_char_count),
            response_message_count=int(response_message_count),
            response_part_count=int(response_part_count),
            event_payload={**usage_data, **extra},
        )
        return request_id

    def record_model_attempt(
        self,
        *,
        model_name: str,
        model_attempt: int = 0,
        started_at_utc: str | None = None,
        finished_at_utc: str | None = None,
        success: bool = True,
        usage: object = None,
        error: BaseException | str | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        **extra: object,
    ) -> None:
        """Record one complete model-tier attempt"""
        if not self.enabled:
            return
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id
        )
        started = started_at_utc or util_now_fallback(finished_at_utc)
        finished = finished_at_utc or utc_now_iso()
        usage_data = usage_fields(usage)
        error_type = type(error).__name__ if isinstance(error, BaseException) else ""
        _ = self.record_event(
            EventType.MODEL_ATTEMPT,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=finished,
            model_name=model_name,
            model_attempt=int(model_attempt),
            started_at_utc=started,
            finished_at_utc=finished,
            duration_ms=duration_ms(started, finished),
            success=bool(success),
            error_type=error_type,
            error_message=(
                safe_truncate(
                    str(error), self.max_payload_chars, enabled=self.capture_content
                )
                if error
                else ""
            ),
            event_payload={**usage_data, **extra},
        )

    # ------------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------------
    def _tool_attempt_index(self, turn_id: int | None, tool_name: str) -> int:
        """Allocate the next attempt number for a tool within a turn."""
        key = (turn_id, tool_name)
        current = self._tool_attempt_indices.get(key, 0) + 1
        self._tool_attempt_indices[key] = current
        return current

    def start_tool_call(
        self,
        tool_name: str,
        *,
        tool_call_id: str | None = None,
        tool_attempt_index: int | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        args: object = None,
        args_json: str | None = None,
        args_hash: str | None = None,
        args_char_count: int | None = None,
        retry_number: int | None = None,
        max_retries: int | None = None,
        model_name: str | None = None,
        request_step: int | None = None,
        tool_kind: str = "function",
        started_at_utc: str | None = None,
        **extra: object,
    ) -> str:
        """Open a tool-attempt record"""
        tool_call_id = tool_call_id or uuid.uuid4().hex
        if not self.enabled:
            return tool_call_id
        # Tool attempts are paired by ID so retries remain separate rows
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id, role=role, team=team
        )
        started = started_at_utc or utc_now_iso()
        normalised = (
            normalise_tool_args(args) if args is not None else (args_json or "")
        )
        args_hash = args_hash or (sha256_text(normalised) if normalised else "")
        args_char_count = (
            text_length(normalised) if args_char_count is None else int(args_char_count)
        )
        attempt_index = tool_attempt_index or self._tool_attempt_index(
            context["turn_id"], tool_name
        )
        _ = self.record_event(
            EventType.TOOL_CALL_STARTED,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=started,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            tool_attempt_index=attempt_index,
            role=context["role"],
            team=context["team"],
            started_at_utc=started,
            args_json=safe_truncate(
                normalised, self.max_payload_chars, enabled=self.capture_content
            ),
            args_hash=args_hash,
            args_char_count=args_char_count,
            retry_number=retry_number,
            max_retries=max_retries,
            model_name=model_name or (self.active_turn or {}).get("model_name", ""),
            request_step=request_step,
            tool_kind=tool_kind,
            event_payload=extra,
        )
        return tool_call_id

    def finish_tool_call(
        self,
        tool_call_id: str,
        *,
        success: bool = True,
        failure_stage: str = "",
        error: BaseException | str | None = None,
        error_type: str = "",
        error_message: str = "",
        guardrail_type: str = "",
        result: object = None,
        result_type: str = "",
        result_char_count: int | None = None,
        finished_at_utc: str | None = None,
        duration_ms_value: float | None = None,
        **extra: object,
    ) -> None:
        """Close a tool-attempt record with success or failure data"""
        if not self.enabled:
            return
        finished = finished_at_utc or utc_now_iso()
        start_event = next(
            (
                event
                for event in reversed(self.events)
                if event.event_type == EventType.TOOL_CALL_STARTED.value
                and event.payload.get("tool_call_id") == tool_call_id
            ),
            None,
        )
        started = start_event.payload.get("started_at_utc") if start_event else finished
        if error_type == "" and isinstance(error, BaseException):
            error_type = type(error).__name__
        if error_message == "" and error is not None:
            error_message = str(error)
        if result_type == "" and result is not None:
            result_type = type(result).__name__
        if result_char_count is None:
            result_char_count = text_length(result)
        result_text = (
            ""
            if result is None
            else (result if isinstance(result, str) else compact_json(result))
        )
        payload: AnalyticsPayload = {
            "tool_call_id": tool_call_id,
            "success": bool(success),
            "failure_stage": failure_stage,
            "error_type": error_type,
            "error_message": safe_truncate(
                error_message, self.max_payload_chars, enabled=self.capture_content
            ),
            "guardrail_type": guardrail_type,
            "finished_at_utc": finished,
            "duration_ms": (
                duration_ms_value
                if duration_ms_value is not None
                else _duration_between(started, finished)
            ),
            "result_type": result_type,
            "result_char_count": int(result_char_count or 0),
            "result_preview": safe_truncate(
                result_text, self.max_payload_chars, enabled=self.capture_content
            ),
            **extra,
        }
        if start_event is not None:
            _ = payload.setdefault("tool_name", start_event.payload.get("tool_name", ""))
            _ = payload.setdefault(
                "tool_attempt_index", start_event.payload.get("tool_attempt_index", 0)
            )
            _ = payload.setdefault("args_hash", start_event.payload.get("args_hash", ""))
            _ = payload.setdefault("args_json", start_event.payload.get("args_json", ""))
            _ = payload.setdefault(
                "args_char_count", start_event.payload.get("args_char_count", 0)
            )
            _ = payload.setdefault("retry_number", start_event.payload.get("retry_number"))
            _ = payload.setdefault("max_retries", start_event.payload.get("max_retries"))
            _ = payload.setdefault("model_name", start_event.payload.get("model_name", ""))
            _ = payload.setdefault("request_step", start_event.payload.get("request_step"))
            _ = payload.setdefault("role", start_event.payload.get("role", ""))
            _ = payload.setdefault("team", start_event.payload.get("team", ""))
            _ = payload.setdefault(
                "tool_kind", start_event.payload.get("tool_kind", "function")
            )
        _ = self.record_event(
            EventType.TOOL_CALL_FINISHED,
            turn_id=start_event.turn_id if start_event else _UNSET,
            task_id=start_event.task_id if start_event else _UNSET,
            agent_id=start_event.agent_id if start_event else _UNSET,
            timestamp_utc=finished,
            event_payload=payload,
        )

    def record_tool_call(
        self,
        tool_name: str,
        *,
        tool_call_id: str | None = None,
        success: bool = True,
        failure_stage: str = "",
        error: BaseException | str | None = None,
        error_type: str = "",
        error_message: str = "",
        guardrail_type: str = "",
        args: object = None,
        args_json: str = "",
        args_hash: str = "",
        result: object = None,
        result_type: str = "",
        result_char_count: int | None = None,
        started_at_utc: str | None = None,
        finished_at_utc: str | None = None,
        duration_ms_value: float | None = None,
        tool_kind: str = "function",
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        role: str | None = None,
        team: str | None = None,
        retry_number: int | None = None,
        max_retries: int | None = None,
        model_name: str | None = None,
        request_step: int | None = None,
        tool_attempt_index: int | None = None,
        **extra: object,
    ) -> str:
        """Record one complete tool attempt in a single call."""

        tool_call_id = tool_call_id or uuid.uuid4().hex
        if not self.enabled:
            return tool_call_id
        # Build a complete attempt row when the normal tool hooks are bypassed
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id, role=role, team=team
        )
        started = started_at_utc or util_now_fallback(finished_at_utc)
        finished = finished_at_utc or utc_now_iso()
        normalised = normalise_tool_args(args) if args is not None else args_json
        args_hash = args_hash or (sha256_text(normalised) if normalised else "")
        if error_type == "" and isinstance(error, BaseException):
            error_type = type(error).__name__
        if error_message == "" and error is not None:
            error_message = str(error)
        if result_type == "" and result is not None:
            result_type = type(result).__name__
        if result_char_count is None:
            result_char_count = text_length(result)
        attempt_index = (
            tool_attempt_index
            if tool_attempt_index is not None
            else self._tool_attempt_index(context["turn_id"], tool_name)
        )
        result_text = (
            ""
            if result is None
            else (result if isinstance(result, str) else compact_json(result))
        )
        _ = self.record_event(
            EventType.TOOL_CALL,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=finished,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            tool_attempt_index=attempt_index,
            role=context["role"],
            team=context["team"],
            started_at_utc=started,
            finished_at_utc=finished,
            duration_ms=(
                duration_ms_value
                if duration_ms_value is not None
                else _duration_between(started, finished)
            ),
            success=bool(success),
            failure_stage=failure_stage,
            error_type=error_type,
            error_message=safe_truncate(
                error_message, self.max_payload_chars, enabled=self.capture_content
            ),
            guardrail_type=guardrail_type,
            args_json=safe_truncate(
                normalised, self.max_payload_chars, enabled=self.capture_content
            ),
            args_hash=args_hash,
            args_char_count=text_length(normalised),
            retry_number=retry_number,
            max_retries=max_retries,
            result_type=result_type,
            result_char_count=int(result_char_count or 0),
            result_preview=safe_truncate(
                result_text, self.max_payload_chars, enabled=self.capture_content
            ),
            model_name=model_name or (self.active_turn or {}).get("model_name", ""),
            request_step=request_step,
            tool_kind=tool_kind,
            event_payload=extra,
        )
        return tool_call_id

    # ------------------------------------------------------------------
    # Guardrails, tasks, communication and context
    # ------------------------------------------------------------------
    def record_guardrail(
        self,
        guardrail_type: str,
        *,
        message: str = "",
        severity: str = "warning",
        action_taken: str = "retry",
        tool_name: str = "",
        tool_args_hash: str = "",
        limit_name: str = "",
        threshold: int | float | None = None,
        observed: int | float | None = None,
        requests_left: int | None = None,
        warn_at: int | None = None,
        existing_task_id: int | None = None,
        existing_task_status: str = "",
        model_name: str | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        **extra: object,
    ) -> GuardrailRecord:
        """Record one guardrail warning, rejection or escalation"""
        record = GuardrailRecord(
            guardrail_type=guardrail_type,
            severity=severity,
            action_taken=action_taken,
            tool_name=tool_name,
            tool_args_hash=tool_args_hash,
            limit_name=limit_name,
            threshold=threshold,
            observed=observed,
            requests_left=requests_left,
            warn_at=warn_at,
            existing_task_id=existing_task_id,
            existing_task_status=existing_task_status,
            model_name=model_name or "",
            message=message,
        )
        if not self.enabled:
            return record
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id
        )
        event = self.record_event(
            EventType.GUARDRAIL,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            role=context["role"],
            team=context["team"],
            guardrail_type=guardrail_type,
            severity=severity,
            action_taken=action_taken,
            tool_name=tool_name,
            tool_args_hash=tool_args_hash,
            limit_name=limit_name,
            threshold=threshold,
            observed=observed,
            requests_left=requests_left,
            warn_at=warn_at,
            existing_task_id=existing_task_id,
            existing_task_status=existing_task_status,
            model_name=model_name or (self.active_turn or {}).get("model_name", ""),
            message=safe_truncate(
                message if self.capture_content else _first_line(message),
                self.max_payload_chars,
                enabled=True,
            ),
            event_payload=extra,
        )
        if event is not None:
            record.event_id = event.event_id
            record.run_id = event.run_id
            record.timestamp_utc = event.timestamp_utc
            record.turn_id = event.turn_id
            record.task_id = event.task_id
            record.agent_id = event.agent_id
            record.payload_json = event.payload_json
        return record

    def record_task_created(
        self,
        task: TaskLike | None = None,
        *,
        task_id: int | None = None,
        parent_id: int | None = None,
        assignee_id: str = "",
        depth: int | None = None,
        description: str = "",
        thread_id: int | None = None,
        **extra: object,
    ) -> None:
        """Record task creation and its tree metadata"""
        if not self.enabled:
            return
        task_id = (
            task_id if task_id is not None else (task.id if task is not None else None)
        )
        parent_id = (
            parent_id
            if parent_id is not None
            else (task.parent_id if task is not None else None)
        )
        assignee_id = assignee_id or (task.assignee_id if task is not None else "")
        depth = depth if depth is not None else (task.depth if task is not None else 0)
        description = description or (task.description if task is not None else "")
        thread_id = (
            thread_id
            if thread_id is not None
            else (task.thread_id if task is not None else None)
        )
        _ = self.record_event(
            EventType.TASK_CREATED,
            task_id=task_id,
            agent_id=assignee_id,
            timestamp_utc=utc_now_iso(),
            parent_id=parent_id,
            assignee_id=assignee_id,
            depth=int(depth),
            description_length=text_length(description),
            status=_status_value(task.status if task is not None else "pending"),
            thread_id=thread_id,
            event_payload=extra,
        )

    def record_task_finished(
        self,
        task: TaskLike | None = None,
        *,
        task_id: int | None = None,
        status: str = "",
        result: str | None = None,
        parent_notified: bool = False,
        **extra: object,
    ) -> None:
        """Record terminal task status and result length"""
        if not self.enabled:
            return
        task_id = (
            task_id if task_id is not None else (task.id if task is not None else None)
        )
        if task_id is None:
            return
        if int(task_id) in self._closed_tasks:
            return
        self._closed_tasks.add(int(task_id))
        status = status or _status_value(task.status if task is not None else "")
        result = (
            result
            if result is not None
            else (task.result if task is not None else None)
        )
        _ = self.record_event(
            EventType.TASK_FINISHED,
            task_id=int(task_id),
            agent_id=task.assignee_id if task is not None else None,
            timestamp_utc=utc_now_iso(),
            status=status,
            result_length=text_length(result),
            parent_notified=bool(parent_notified),
            thread_id=task.thread_id if task is not None else None,
            event_payload=extra,
        )

    def record_message(
        self,
        message: MessageLike | None = None,
        *,
        sender_id: str = "",
        recipient_id: str = "",
        subject: str = "",
        content: str = "",
        thread_id: int | None = None,
        same_team: bool | None = None,
        cross_team: bool | None = None,
        message_category: str = "general",
        timestamp_utc: str | None = None,
        **extra: object,
    ) -> None:
        """Record one email-like message and its thread metadata"""
        if message is not None:
            sender_id = sender_id or (message.sender_id or "")
            recipient_id = recipient_id or message.recipient_id
            subject = subject or message.subject
            content = content or message.content
            thread_id = thread_id if thread_id is not None else message.thread_id
            if timestamp_utc is None:
                timestamp_utc = format_timestamp(message.timestamp)
        if not self.enabled:
            return
        context = self._resolve_context()
        timestamp_utc = timestamp_utc or utc_now_iso()
        if same_team is None and sender_id and recipient_id:
            sender = self.agents.get(sender_id)
            recipient = self.agents.get(recipient_id)
            sender_team = sender.team if sender is not None else ""
            recipient_team = recipient.team if recipient is not None else ""
            if sender_team and recipient_team:
                same_team = sender_team == recipient_team
        if cross_team is None and same_team is not None:
            cross_team = not same_team
        _ = self.record_event(
            EventType.MESSAGE_SENT,
            timestamp_utc=timestamp_utc,
            message_index=self._next_message_index,
            thread_id=thread_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            subject_length=text_length(subject),
            subject=safe_truncate(
                subject, self.max_payload_chars, enabled=self.capture_content
            ),
            content_length=text_length(content),
            content=safe_truncate(
                content, self.max_payload_chars, enabled=self.capture_content
            ),
            same_team=same_team,
            cross_team=cross_team,
            message_category=message_category,
            role=context["role"],
            team=context["team"],
            event_payload=extra,
        )
        self._next_message_index += 1

    def record_thread_created(
        self,
        thread_id: int,
        *,
        participants: Iterable[str] | str | None = None,
        cross_team: bool = False,
        linked_task_ids: Iterable[int] | str | None = None,
        **extra: object,
    ) -> None:
        """Record the participants and links of a new thread"""
        if not self.enabled or thread_id in self._threads_created:
            return
        self._threads_created.add(thread_id)
        if participants is not None and not isinstance(participants, str):
            participants = compact_json(sorted(str(item) for item in participants))
        _ = self.record_event(
            EventType.THREAD_CREATED,
            thread_id=thread_id,
            participants=str(participants or ""),
            cross_team=bool(cross_team),
            linked_task_ids=compact_json(linked_task_ids or []),
            event_payload=extra,
        )

    def record_context(
        self,
        *,
        operation: str = "",
        thread_id: int | None = None,
        message_count: int = 0,
        char_count: int = 0,
        load_thread_calls: int = 0,
        unload_thread_calls: int = 0,
        chars_added: int = 0,
        chars_removed: int = 0,
        estimated_tokens_removed: int | None = None,
        tool_calls_before: int = 0,
        tool_calls_after: int = 0,
        request_step: int | None = None,
        turn_id: int | None | _UnsetType = _UNSET,
        task_id: int | None | _UnsetType = _UNSET,
        agent_id: str | None | _UnsetType = _UNSET,
        **extra: object,
    ) -> None:
        """Record a context load, unload or compaction operation"""
        if not self.enabled:
            return
        context = self._resolve_context(
            turn_id=turn_id, task_id=task_id, agent_id=agent_id
        )
        if estimated_tokens_removed is None:
            estimated_tokens_removed = int(chars_removed / 4)
        _ = self.record_event(
            EventType.CONTEXT,
            turn_id=context["turn_id"],
            task_id=context["task_id"],
            agent_id=context["agent_id"],
            timestamp_utc=utc_now_iso(),
            operation=operation,
            thread_id=thread_id,
            message_count=int(message_count),
            char_count=int(char_count),
            load_thread_calls=int(load_thread_calls),
            unload_thread_calls=int(unload_thread_calls),
            chars_added=int(chars_added),
            chars_removed=int(chars_removed),
            estimated_tokens_removed=int(estimated_tokens_removed),
            tool_calls_before=int(tool_calls_before),
            tool_calls_after=int(tool_calls_after),
            request_step=request_step,
            event_payload=extra,
        )

    # ------------------------------------------------------------------
    # Export helpers
    # ------------------------------------------------------------------
    def export(
        self,
        destination: str | Path | None = None,
        *,
        output_dir: str | Path | None = None,
        run_dir: str | Path | None = None,
    ) -> Path:
        """Export the current run and return the run directory."""

        target = destination or output_dir or run_dir
        if not self.enabled:
            return Path(target or self.output_dir)
        # Lazy import keeps the recorder importable without the exporter
        from matura.analytics.csv_export import CsvExporter

        exporter = CsvExporter()
        self._export_path = exporter.export(self, output_dir=target)
        return self._export_path

    @property
    def export_path(self) -> Path | None:
        """Path of the most recent analytics export, if one has been written."""

        return self._export_path

    # Read-only derived views always reflect the canonical event stream
    def _aggregate(self) -> AnalyticsAggregator:
        from matura.analytics.aggregation import AnalyticsAggregator

        return AnalyticsAggregator(self)

    @property
    def requests(self) -> list[AnalyticsRow]:
        """Return projected request rows from the current event stream"""
        return self._aggregate().request_rows()

    @property
    def request_records(self) -> list[AnalyticsRow]:
        """Alias for `requests`"""
        return self.requests

    @property
    def tool_calls(self) -> list[AnalyticsRow]:
        """Return projected tool-call rows from the event stream"""
        return self._aggregate().tool_call_rows()

    @property
    def tool_call_records(self) -> list[AnalyticsRow]:
        """Alias for `tool_calls`"""
        return self.tool_calls

    @property
    def guardrail_events(self) -> list[AnalyticsRow]:
        """Return projected guardrail rows from the event stream"""
        return self._aggregate().guardrail_rows()

    @property
    def guardrail_records(self) -> list[AnalyticsRow]:
        """Alias for `guardrail_events`"""
        return self.guardrail_events

    @property
    def turns(self) -> list[AnalyticsRow]:
        """Return projected turn rows from the event stream"""
        return self._aggregate().turn_rows()

    @property
    def tasks(self) -> list[AnalyticsRow]:
        """Return projected task rows from the event stream"""
        return self._aggregate().task_rows()

    @property
    def tasks_rows(self) -> list[AnalyticsRow]:
        """Alias for `tasks`"""
        return self.tasks

    @property
    def messages(self) -> list[AnalyticsRow]:
        """Return projected message rows from the event stream"""
        return self._aggregate().message_rows()

    @property
    def threads(self) -> list[AnalyticsRow]:
        """Return projected thread rows from the event stream"""
        return self._aggregate().thread_rows()

    @property
    def context_rows(self) -> list[AnalyticsRow]:
        """Return projected context-operation rows from the event stream"""
        return self._aggregate().context_rows()

    @classmethod
    def from_settings(
        cls,
        workflow_name: str = "unknown",
        *,
        run_id: str | None = None,
        output_dir: str | Path | None = None,
        enabled: bool | None = None,
        capture_content: bool | None = None,
        max_payload_chars: int | None = None,
        include_events: bool | None = None,
        auto_export: bool = True,
    ) -> AnalyticsRecorder:
        """Return projected context-operation rows from the event stream"""
        """Return projected thread rows from the event stream"""
        """Return projected message rows from the event stream"""
        """Alias for `tasks`"""
        """Return projected task rows from the event stream"""
        """Return projected turn rows from the event stream"""
        """Alias for `guardrail_events`"""
        """Return projected guardrail rows from the event stream"""
        """Alias for `tool_calls`"""
        """Return projected tool-call rows from the event stream"""
        """Alias for `requests` used by external reporting code"""
        """Return projected request rows from the current event stream"""
        """Create a recorder using the application's analytics settings."""

        return cls(
            run_id=run_id,
            workflow_name=workflow_name,
            output_dir=output_dir,
            enabled=enabled,
            capture_content=capture_content,
            max_payload_chars=max_payload_chars,
            include_events=include_events,
            auto_export=auto_export,
        )

    def finish_and_export(
        self,
        *,
        root_task_status: str = "",
        root_result_length: int = 0,
        stop_reason: str = "",
        max_events_reached: bool = False,
        destination: str | Path | None = None,
        output_dir: str | Path | None = None,
        **kwargs: object,
    ) -> Path:
        """Finalise the run and write all analytics output files"""
        _ = self.finish_run(
            root_task_status=root_task_status,
            root_result_length=root_result_length,
            stop_reason=stop_reason,
            max_events_reached=max_events_reached,
            **kwargs,
        )
        return self.export(destination or output_dir)


def util_now_fallback(reference: str | None) -> str:
    """Return an explicit timestamp or the current UTC time."""

    return reference or utc_now_iso()


__all__ = ["AnalyticsRecorder", "usage_fields", "util_now_fallback"]
