#!/usr/bin/env python3
"""Render a human-readable HTML summary for one or more analytics runs.

The analytics exporter writes CSV tables into the configured
`ANALYTICS_OUTPUT_DIR`, for example `analytics/runs/<timestamp>_<short-id>/`.
This script reads those files without importing the application and renders
`summary.html` next to them.

Usage:
    python analytics/render_summary.py
    python analytics/render_summary.py analytics/runs/<run-directory>
    python analytics/render_summary.py analytics/runs

This file was written by AI and verified by a human.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_RUNS_DIR = SCRIPT_DIR / "runs"
DEFAULT_TEMPLATE = SCRIPT_DIR / "summary_template.html.j2"
DEFAULT_OUTPUT_NAME = "summary.html"

# Friendly names for guardrail counters from the summary CSVs
GUARDRAIL_COUNTER_LABELS: dict[str, str] = {
    "guardrail_tool_call_budget_exceeded": "Tool call budget exceeded",
    "guardrail_repeated_tool_streak": "Repeated tool streak",
    "guardrail_repeated_tool_total": "Repeated tool calls",
    "guardrail_duplicate_delegation": "Duplicate delegation",
    "guardrail_max_delegation_depth": "Max delegation depth",
    "guardrail_invalid_assignee": "Invalid assignee",
    "guardrail_near_request_limit_warning": "Near request limit",
    "guardrail_request_limit_tools_removed": "Request limit tools removed",
    "guardrail_request_limit_exceeded": "Request limit exceeded",
    "guardrail_model_escalation": "Model escalation",
    "guardrail_model_escalation_exhausted": "Model escalation exhausted",
    "guardrail_tool_validation_failed": "Tool validation failed",
    "guardrail_agent_run_error": "Agent run error",
}

GUARDRAIL_TYPE_LABELS: dict[str, str] = {
    "TOOL_CALL_BUDGET_EXCEEDED": "Tool call budget exceeded",
    "REPEATED_TOOL_STREAK": "Repeated tool streak",
    "REPEATED_TOOL_TOTAL": "Repeated tool calls",
    "DUPLICATE_DELEGATION": "Duplicate delegation",
    "MAX_DELEGATION_DEPTH": "Max delegation depth",
    "INVALID_ASSIGNEE": "Invalid assignee",
    "NEAR_REQUEST_LIMIT_WARNING": "Near request limit",
    "REQUEST_LIMIT_TOOLS_REMOVED": "Request limit tools removed",
    "REQUEST_LIMIT_EXCEEDED": "Request limit exceeded",
    "MODEL_ESCALATION": "Model escalation",
    "MODEL_ESCALATION_EXHAUSTED": "Model escalation exhausted",
    "TOOL_VALIDATION_FAILED": "Tool validation failed",
    "AGENT_RUN_ERROR": "Agent run error",
}

CANONICAL_TABLES = (
    "run_summary.csv",
    "agent_summary.csv",
    "team_summary.csv",
    "model_summary.csv",
    "tasks.csv",
    "turns.csv",
    "tool_calls.csv",
    "guardrail_events.csv",
    "messages.csv",
    "threads.csv",
    "manifest.csv",
)


# ---------------------------------------------------------------------------
# CSV parsing helpers
# ---------------------------------------------------------------------------


def read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV table, returning an empty list when the file is absent."""

    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _number(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _integer(value: object) -> int | None:
    number = _number(value)
    if number is None:
        return None
    return int(number)


def _positive(value: object) -> float | None:
    number = _number(value)
    return number if number is not None and number > 0 else None


def _positive_int(value: object) -> int | None:
    number = _positive(value)
    return None if number is None else int(number)


def _truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _json_list(value: object) -> list[str]:
    text = _text(value)
    if not text:
        return []
    try:
        decoded = json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError):
        return [part.strip() for part in text.split(",") if part.strip()]
    if isinstance(decoded, list):
        return [str(item) for item in decoded if str(item).strip()]
    return []


def format_integer(value: object) -> str:
    """Format a numeric value with thousands separators"""
    number = _number(value)
    if number is None:
        return _text(value)
    return f"{int(round(number)):,}"


def format_number(value: object) -> str:
    """Format a numeric value with up to two decimal places"""
    number = _number(value)
    if number is None:
        return _text(value)
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.3f}".rstrip("0").rstrip(".")


def format_percent(value: object) -> str:
    """Format a ratio or percentage value for display"""
    number = _number(value)
    if number is None:
        return ""
    return f"{number * 100:.1f}%".replace(".0%", "%")


def format_duration(value: object) -> str:
    """Format a millisecond duration for human readers"""
    number = _number(value)
    if number is None or number < 0:
        return ""
    if number < 1:
        return "<1 ms"
    if number < 1_000:
        return f"{number:.0f} ms"
    seconds = number / 1_000
    if seconds < 60:
        return f"{seconds:.1f} s".replace(".0 s", " s")
    minutes, remaining = divmod(round(seconds), 60)
    if minutes < 60:
        return f"{minutes}m {remaining}s" if remaining else f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m" if minutes else f"{hours}h"


def format_timestamp(value: object) -> str:
    """Format an ISO timestamp for display"""
    text = _text(value)
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    return parsed.strftime("%Y-%m-%d %H:%M:%S UTC")


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    """Return a singular or plural word for a count"""
    word = singular if count == 1 else (plural_form or f"{singular}s")
    return f"{count:,} {word}"


def fact(label: str, value: object) -> dict[str, str]:
    """Build one label/value card for the template"""
    return {"label": label, "value": str(value)}


def _truncate(text: str, limit: int = 500) -> str:
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}…"


# ---------------------------------------------------------------------------
# Presentation helpers
# ---------------------------------------------------------------------------


def status_tone(status: object) -> str:
    """Map a task status to a CSS tone"""
    value = _text(status).lower().replace("_", " ")
    if value in {"done", "completed", "complete", "success", "succeeded"}:
        return "success"
    if any(token in value for token in ("fail", "error", "cancel", "exhausted")):
        return "danger"
    if any(token in value for token in ("pending", "progress", "incomplete", "warning")):
        return "warning"
    return "info"


def outcome_tone(outcome: object) -> str:
    """Map a turn outcome to a CSS tone"""
    value = _text(outcome).lower().replace("_", " ")
    if value in {"done", "completed", "complete", "success", "succeeded"}:
        return "success"
    if any(token in value for token in ("fail", "error", "cancel")):
        return "danger"
    if value in {"incomplete", "partial", "pending"}:
        return "warning"
    return "info"


def _guardrail_summary_from_row(row: dict[str, str]) -> list[dict[str, str]]:
    facts: list[dict[str, str]] = []
    for column, label in GUARDRAIL_COUNTER_LABELS.items():
        count = _positive_int(row.get(column))
        if count:
            facts.append(fact(label, format_integer(count)))
    return facts


def _agent_tool_rows(
    tool_calls: Iterable[dict[str, str]],
) -> dict[str, list[dict[str, object]]]:
    calls: dict[str, Counter[str]] = defaultdict(Counter)
    failures: dict[str, Counter[str]] = defaultdict(Counter)
    for row in tool_calls:
        agent = _text(row.get("agent_id")) or "unknown"
        tool = _text(row.get("tool_name")) or "unknown"
        calls[agent][tool] += 1
        if not _truthy(row.get("success")):
            failures[agent][tool] += 1

    result: dict[str, list[dict[str, object]]] = {}
    for agent, counter in calls.items():
        result[agent] = [
            {
                "name": tool,
                "calls": count,
                "failures": failures[agent][tool],
            }
            for tool, count in sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        ]
    return result


def _build_agent_reports(
    rows: Sequence[dict[str, str]],
    tool_calls: Sequence[dict[str, str]],
) -> list[dict[str, object]]:
    """Build per-agent report sections from summary and tool rows"""
    tools_by_agent = _agent_tool_rows(tool_calls)
    reports: list[dict[str, object]] = []
    for row in rows:
        agent_id = _text(row.get("agent_id")) or "unknown"
        role = _text(row.get("role"))
        team = _text(row.get("team"))
        facts: list[dict[str, str]] = []

        turns = _positive_int(row.get("turns"))
        if turns:
            facts.append(fact("Turns", format_integer(turns)))

        tasks_assigned = _positive_int(row.get("tasks_assigned"))
        if tasks_assigned:
            facts.append(fact("Tasks assigned", format_integer(tasks_assigned)))
            tasks_done = _positive_int(row.get("tasks_done"))
            if tasks_done:
                facts.append(fact("Tasks completed", format_integer(tasks_done)))
            tasks_failed = _positive_int(row.get("tasks_failed"))
            if tasks_failed:
                facts.append(fact("Tasks failed", format_integer(tasks_failed)))

        requests = _positive_int(row.get("requests"))
        if requests:
            facts.append(fact("Requests", format_integer(requests)))
            request_failures = _positive_int(row.get("request_failures"))
            if request_failures:
                facts.append(fact("Request failures", format_integer(request_failures)))

        tool_attempts = _positive_int(row.get("tool_calls_attempted"))
        if tool_attempts:
            facts.append(fact("Tool calls", format_integer(tool_attempts)))
            distinct_tools = _positive_int(row.get("distinct_tools_attempted"))
            if distinct_tools:
                facts.append(fact("Distinct tools", format_integer(distinct_tools)))
            tool_failures = _positive_int(row.get("tool_calls_failed"))
            if tool_failures:
                facts.append(fact("Failed tool calls", format_integer(tool_failures)))
                success_rate = _positive(row.get("tool_success_rate"))
                if success_rate is not None:
                    facts.append(fact("Tool success rate", format_percent(success_rate)))

        guardrails = _positive_int(row.get("guardrail_events_total"))
        if guardrails:
            facts.append(fact("Guardrail events", format_integer(guardrails)))
            facts.extend(_guardrail_summary_from_row(row))

        total_tokens = _positive_int(row.get("total_tokens"))
        if total_tokens:
            token_detail: list[str] = []
            input_tokens = _positive_int(row.get("input_tokens"))
            output_tokens = _positive_int(row.get("output_tokens"))
            if input_tokens:
                token_detail.append(f"{format_integer(input_tokens)} input")
            if output_tokens:
                token_detail.append(f"{format_integer(output_tokens)} output")
            value = format_integer(total_tokens)
            if token_detail:
                value += f" ({' / '.join(token_detail)})"
            facts.append(fact("Tokens", value))
            cache_read = _positive_int(row.get("cache_read_tokens"))
            if cache_read:
                facts.append(fact("Cache reads", format_integer(cache_read)))
            cache_write = _positive_int(row.get("cache_write_tokens"))
            if cache_write:
                facts.append(fact("Cache writes", format_integer(cache_write)))

        cost = _positive(row.get("cost"))
        if cost is not None:
            facts.append(fact("Cost", format_number(cost)))

        messages_sent = _positive_int(row.get("messages_sent"))
        messages_received = _positive_int(row.get("messages_received"))
        if messages_sent:
            facts.append(fact("Messages sent", format_integer(messages_sent)))
        if messages_received:
            facts.append(fact("Messages received", format_integer(messages_received)))
        cross_team_messages = _positive_int(row.get("cross_team_messages"))
        if cross_team_messages:
            facts.append(fact("Cross-team messages", format_integer(cross_team_messages)))
        threads = _positive_int(row.get("threads_participated"))
        if threads:
            facts.append(fact("Threads", format_integer(threads)))

        load_threads = _positive_int(row.get("load_thread_calls"))
        if load_threads:
            facts.append(fact("Thread loads", format_integer(load_threads)))
        unload_threads = _positive_int(row.get("unload_thread_calls"))
        if unload_threads:
            facts.append(fact("Thread unloads", format_integer(unload_threads)))

        subtitle_parts = [f"team {team}"] if team else []
        reports.append(
            {
                "name": agent_id,
                "role": role or "agent",
                "subtitle": " · ".join(subtitle_parts),
                "facts": facts,
                "tools": tools_by_agent.get(agent_id, []) if tool_attempts else [],
            }
        )
    return reports


def _build_team_reports(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """Build per-team report sections from team summary rows"""
    reports: list[dict[str, object]] = []
    for row in rows:
        facts: list[dict[str, str]] = []
        for column, label in (
            ("agents", "Agents"),
            ("turns", "Turns"),
            ("tasks_assigned", "Tasks assigned"),
            ("tasks_done", "Tasks completed"),
            ("tasks_failed", "Tasks failed"),
            ("requests", "Requests"),
            ("request_failures", "Request failures"),
            ("tool_calls_attempted", "Tool calls"),
            ("tool_calls_failed", "Failed tool calls"),
            ("distinct_tools", "Distinct tools"),
            ("guardrail_events_total", "Guardrail events"),
            ("messages_sent", "Messages sent"),
            ("cross_team_messages", "Cross-team messages"),
        ):
            count = _positive_int(row.get(column))
            if count:
                facts.append(fact(label, format_integer(count)))
        facts.extend(_guardrail_summary_from_row(row))

        total_tokens = _positive_int(row.get("total_tokens"))
        if total_tokens:
            facts.append(fact("Tokens", format_integer(total_tokens)))
        cost = _positive(row.get("cost"))
        if cost is not None:
            facts.append(fact("Cost", format_number(cost)))
        cross_team_ratio = _positive(row.get("cross_team_ratio"))
        if cross_team_ratio is not None:
            facts.append(fact("Cross-team share", format_percent(cross_team_ratio)))

        reports.append({"name": _text(row.get("team")) or "unknown", "facts": facts})
    return reports


def _build_model_reports(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """Build per-model report sections from model summary rows"""
    reports: list[dict[str, object]] = []
    for row in rows:
        facts: list[dict[str, str]] = []
        requests = _positive_int(row.get("requests"))
        if requests:
            facts.append(fact("Requests", format_integer(requests)))
        failures = _positive_int(row.get("request_failures"))
        if failures:
            facts.append(fact("Request failures", format_integer(failures)))

        total_tokens = _positive_int(row.get("total_tokens"))
        if total_tokens:
            token_detail: list[str] = []
            input_tokens = _positive_int(row.get("input_tokens"))
            output_tokens = _positive_int(row.get("output_tokens"))
            if input_tokens:
                token_detail.append(f"{format_integer(input_tokens)} input")
            if output_tokens:
                token_detail.append(f"{format_integer(output_tokens)} output")
            value = format_integer(total_tokens)
            if token_detail:
                value += f" ({' / '.join(token_detail)})"
            facts.append(fact("Tokens", value))

        for column, label in (
            ("tool_calls_attempted", "Tool calls"),
            ("tool_calls_failed", "Failed tool calls"),
            ("guardrail_events_total", "Guardrail events"),
            ("model_escalations", "Model escalations"),
            ("request_limit_hits", "Request limit hits"),
        ):
            count = _positive_int(row.get(column))
            if count:
                facts.append(fact(label, format_integer(count)))
        facts.extend(_guardrail_summary_from_row(row))

        latency = _positive(row.get("avg_request_latency_ms"))
        if latency is not None:
            facts.append(fact("Avg. request latency", format_duration(latency)))
        cost = _positive(row.get("cost"))
        if cost is not None:
            facts.append(fact("Cost", format_number(cost)))

        reports.append({"name": _text(row.get("model_name")) or "unknown", "facts": facts})
    return reports


def _build_task_reports(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """Build the hierarchical task report from task rows"""
    def sort_key(row: dict[str, str]) -> tuple[int, str]:
        # Keep task rows in stable numeric order for the narrative
        task_id = _integer(row.get("task_id"))
        return (task_id if task_id is not None else 10**9, _text(row.get("task_id")))

    reports: list[dict[str, object]] = []
    for row in sorted(rows, key=sort_key):
        task_id = _text(row.get("task_id")) or "?"
        parent_id = _text(row.get("parent_id"))
        status = _text(row.get("status"))
        assignee = _text(row.get("assignee_id"))
        name = f"Task {task_id}" if parent_id else f"Root task {task_id}"
        subtitle_parts: list[str] = []
        depth = _positive_int(row.get("depth"))
        if depth:
            subtitle_parts.append(f"depth {depth}")
        description_length = _positive_int(row.get("description_length"))
        if description_length:
            subtitle_parts.append(f"{format_integer(description_length)}-character brief")

        facts: list[dict[str, str]] = []
        duration = _positive(row.get("total_duration_ms"))
        if duration is None:
            duration = _positive(row.get("execution_duration_ms"))
        if duration is not None:
            facts.append(fact("Duration", format_duration(duration)))
        queue_wait = _positive(row.get("queue_wait_ms"))
        if queue_wait is not None:
            facts.append(fact("Queue wait", format_duration(queue_wait)))
        requests = _positive_int(row.get("requests"))
        if requests:
            facts.append(fact("Requests", format_integer(requests)))
        tool_calls = _positive_int(row.get("tool_calls"))
        if tool_calls:
            facts.append(fact("Tool calls", format_integer(tool_calls)))
        failed_tool_calls = _positive_int(row.get("failed_tool_calls"))
        if failed_tool_calls:
            facts.append(fact("Failed tool calls", format_integer(failed_tool_calls)))
        tokens = _positive_int(row.get("tokens"))
        if tokens:
            facts.append(fact("Tokens", format_integer(tokens)))
        children = _positive_int(row.get("num_child_tasks"))
        if children:
            child_bits = [plural(children, "child", "children")]
            children_done = _positive_int(row.get("num_children_done"))
            if children_done:
                child_bits.append(f"{format_integer(children_done)} done")
            children_failed = _positive_int(row.get("num_children_failed"))
            if children_failed:
                child_bits.append(f"{format_integer(children_failed)} failed")
            facts.append(fact("Children", " · ".join(child_bits)))
        guardrails = _positive_int(row.get("guardrail_events"))
        if guardrails:
            facts.append(fact("Guardrail events", format_integer(guardrails)))
        result_length = _positive_int(row.get("result_length"))
        if result_length:
            facts.append(fact("Result length", format_integer(result_length)))
        cost = _positive(row.get("cost"))
        if cost is not None:
            facts.append(fact("Cost", format_number(cost)))

        reports.append(
            {
                "name": name,
                "assignee": assignee,
                "status": status,
                "status_tone": status_tone(status),
                "subtitle": " · ".join(subtitle_parts),
                "facts": facts,
            }
        )
    return reports


def _build_timeline(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """Build a chronological turn timeline"""
    timeline: list[dict[str, object]] = []
    for row in sorted(rows, key=lambda item: _text(item.get("started_at_utc"))):
        task_id = _text(row.get("task_id"))
        subtitle_parts: list[str] = []
        if task_id:
            subtitle_parts.append(f"Task {task_id}")
        context_end = _positive_int(row.get("context_messages_end"))
        if context_end:
            subtitle_parts.append(f"{format_integer(context_end)} context messages")

        facts: list[dict[str, str]] = []
        duration = _positive(row.get("duration_ms"))
        if duration is not None:
            facts.append(fact("Duration", format_duration(duration)))
        requests = _positive_int(row.get("requests"))
        if requests:
            facts.append(fact("Requests", format_integer(requests)))
        request_failures = _positive_int(row.get("request_failures"))
        if request_failures:
            facts.append(fact("Request failures", format_integer(request_failures)))
        tool_calls = _positive_int(row.get("tool_calls_attempted"))
        if tool_calls:
            facts.append(fact("Tool calls", format_integer(tool_calls)))
        failed_tool_calls = _positive_int(row.get("tool_calls_failed"))
        if failed_tool_calls:
            facts.append(fact("Failed tool calls", format_integer(failed_tool_calls)))
        guardrails = _positive_int(row.get("guardrail_events"))
        if guardrails:
            facts.append(fact("Guardrail events", format_integer(guardrails)))
        tokens = _positive_int(row.get("total_tokens"))
        if tokens:
            facts.append(fact("Tokens", format_integer(tokens)))
        load_threads = _positive_int(row.get("load_thread_calls"))
        if load_threads:
            facts.append(fact("Thread loads", format_integer(load_threads)))
        unload_threads = _positive_int(row.get("unload_thread_calls"))
        if unload_threads:
            facts.append(fact("Thread unloads", format_integer(unload_threads)))
        if _truthy(row.get("complete_task_called")):
            facts.append(fact("Task completion", "called"))
        if _truthy(row.get("model_escalated")):
            facts.append(fact("Model escalated", "yes"))
        if _truthy(row.get("request_limit_hit")):
            facts.append(fact("Request limit", "hit"))

        timeline.append(
            {
                "agent": _text(row.get("agent_id")) or "unknown agent",
                "started": format_timestamp(row.get("started_at_utc")),
                "reason": _text(row.get("reason")).replace("_", " "),
                "outcome": _text(row.get("outcome")).replace("_", " "),
                "outcome_tone": outcome_tone(row.get("outcome")),
                "models": _json_list(row.get("models_used")),
                "subtitle": " · ".join(subtitle_parts),
                "facts": facts,
            }
        )
    return timeline


def _build_tool_reports(rows: Sequence[dict[str, str]]) -> list[dict[str, object]]:
    """Group tool attempts by tool and outcome for the report"""
    stats: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = _text(row.get("tool_name")) or "unknown"
        entry = stats.setdefault(
            name,
            {"calls": 0, "failures": 0, "agents": set(), "durations": []},
        )
        entry["calls"] += 1
        if not _truthy(row.get("success")):
            entry["failures"] += 1
        agent = _text(row.get("agent_id"))
        if agent:
            entry["agents"].add(agent)
        duration = _positive(row.get("duration_ms"))
        if duration is not None:
            entry["durations"].append(duration)

    reports: list[dict[str, object]] = []
    for name, entry in sorted(stats.items(), key=lambda item: (-item[1]["calls"], item[0])):
        facts = [fact("Calls", format_integer(entry["calls"]))]
        if entry["failures"]:
            facts.append(fact("Failures", format_integer(entry["failures"])))
        if entry["agents"]:
            facts.append(fact("Agents", ", ".join(sorted(entry["agents"]))))
        if entry["durations"]:
            average = sum(entry["durations"]) / len(entry["durations"])
            facts.append(fact("Avg. duration", format_duration(average)))
        reports.append({"name": name, "facts": facts})
    return reports


def _build_guardrail_report(rows: Sequence[dict[str, str]]) -> dict[str, object] | None:
    """Build guardrail totals and recent-event details"""
    if not rows:
        return None

    counts: Counter[str] = Counter()
    events: list[dict[str, object]] = []
    for row in sorted(rows, key=lambda item: _text(item.get("timestamp_utc"))):
        raw_type = _text(row.get("guardrail_type")) or "GUARDRAIL"
        label = GUARDRAIL_TYPE_LABELS.get(raw_type, raw_type.replace("_", " ").title())
        counts[label] += 1
        facts: list[dict[str, str]] = []
        tool = _text(row.get("tool_name"))
        if tool:
            facts.append(fact("Tool", tool))
        model = _text(row.get("model_name"))
        if model:
            facts.append(fact("Model", model))
        limit = _text(row.get("limit_name"))
        if limit:
            facts.append(fact("Limit", limit.replace("_", " ")))
        threshold = _positive(row.get("threshold"))
        if threshold is not None:
            facts.append(fact("Threshold", format_number(threshold)))
        observed = _positive(row.get("observed"))
        if observed is not None:
            facts.append(fact("Observed", format_number(observed)))
        requests_left = _positive_int(row.get("requests_left"))
        if requests_left:
            facts.append(fact("Requests left", format_integer(requests_left)))
        existing_task = _text(row.get("existing_task_id"))
        if existing_task:
            facts.append(fact("Existing task", existing_task))
        events.append(
            {
                "type": label,
                "severity": _text(row.get("severity")),
                "action": _text(row.get("action_taken")).replace("_", " "),
                "agent": _text(row.get("agent_id")),
                "timestamp": format_timestamp(row.get("timestamp_utc")),
                "facts": facts,
                "message": _truncate(_text(row.get("message"))),
            }
        )

    summary = [
        {"name": label, "count": count} for label, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {"summary": summary, "events": events}


def _build_communication_report(
    run_summary: dict[str, str],
    messages: Sequence[dict[str, str]],
    threads: Sequence[dict[str, str]],
) -> dict[str, object] | None:
    """Build message and thread communication statistics"""
    messages_total = _positive_int(run_summary.get("messages_total"))
    threads_total = _positive_int(run_summary.get("threads_total"))
    if not messages_total and not threads_total and not messages and not threads:
        return None

    summary: list[dict[str, str]] = []
    if messages_total:
        summary.append(fact("Messages", format_integer(messages_total)))
    if threads_total:
        summary.append(fact("Threads", format_integer(threads_total)))
    cross_team_ratio = _positive(run_summary.get("cross_team_ratio"))
    if cross_team_ratio is not None:
        if cross_team_ratio >= 0.999:
            summary.append(fact("Cross-team communication", "all"))
        else:
            summary.append(fact("Cross-team communication", format_percent(cross_team_ratio)))

    categories = Counter(_text(row.get("message_category")) or "uncategorised" for row in messages)
    category_items = [
        {"name": name.replace("_", " "), "count": count}
        for name, count in sorted(categories.items(), key=lambda item: (-item[1], item[0]))
    ]

    thread_items: list[dict[str, object]] = []
    for row in sorted(threads, key=lambda item: _integer(item.get("thread_id")) or 0):
        facts: list[dict[str, str]] = []
        message_count = _positive_int(row.get("message_count"))
        if message_count:
            facts.append(fact("Messages", format_integer(message_count)))
        duration = _positive(row.get("duration_ms"))
        if duration is not None:
            facts.append(fact("Duration", format_duration(duration)))
        content_length = _positive_int(row.get("total_content_length"))
        if content_length:
            facts.append(fact("Content length", format_integer(content_length)))
        linked_tasks = _json_list(row.get("linked_task_ids"))
        if linked_tasks:
            facts.append(fact("Linked tasks", ", ".join(linked_tasks)))
        thread_items.append(
            {
                "id": _text(row.get("thread_id")) or "?",
                "participants": ", ".join(_json_list(row.get("participants"))),
                "cross_team": _truthy(row.get("cross_team")),
                "facts": facts,
            }
        )

    return {"summary": summary, "categories": category_items, "threads": thread_items}


def _build_kpis(
    run_summary: dict[str, str],
    agents: Sequence[dict[str, object]],
) -> list[dict[str, str]]:
    """Build the headline KPI cards for one run"""
    kpis: list[dict[str, str]] = []

    total_tasks = _positive_int(run_summary.get("total_tasks"))
    tasks_done = _positive_int(run_summary.get("tasks_done"))
    tasks_failed = _positive_int(run_summary.get("tasks_failed"))
    if total_tasks:
        hint_parts: list[str] = []
        if tasks_failed:
            hint_parts.append(f"{format_integer(tasks_failed)} failed")
        kpis.append(
            {
                "label": "Tasks completed",
                "value": f"{format_integer(tasks_done or 0)} / {format_integer(total_tasks)}",
                "hint": " · ".join(hint_parts),
            }
        )

    requests = _positive_int(run_summary.get("total_requests"))
    if requests:
        hint = ""
        request_failures = _positive_int(run_summary.get("request_failures"))
        if request_failures:
            hint = f"{format_integer(request_failures)} failed"
        kpis.append({"label": "Requests", "value": format_integer(requests), "hint": hint})

    tool_calls = _positive_int(run_summary.get("total_tool_calls"))
    if tool_calls:
        hint_parts = []
        tool_failures = _positive_int(run_summary.get("tool_calls_failed"))
        if tool_failures:
            hint_parts.append(f"{format_integer(tool_failures)} failed")
        distinct_tools = _positive_int(run_summary.get("distinct_tools"))
        if distinct_tools:
            hint_parts.append(f"{format_integer(distinct_tools)} distinct")
        kpis.append(
            {
                "label": "Tool calls",
                "value": format_integer(tool_calls),
                "hint": " · ".join(hint_parts),
            }
        )

    total_tokens = _positive_int(run_summary.get("total_tokens"))
    if total_tokens:
        hint_parts = []
        input_tokens = _positive_int(run_summary.get("input_tokens"))
        output_tokens = _positive_int(run_summary.get("output_tokens"))
        if input_tokens:
            hint_parts.append(f"{format_integer(input_tokens)} in")
        if output_tokens:
            hint_parts.append(f"{format_integer(output_tokens)} out")
        kpis.append(
            {
                "label": "Tokens",
                "value": format_integer(total_tokens),
                "hint": " · ".join(hint_parts),
            }
        )

    guardrails = _positive_int(run_summary.get("guardrail_events_total"))
    if guardrails:
        kpis.append(
            {
                "label": "Guardrail events",
                "value": format_integer(guardrails),
                "hint": "",
            }
        )

    messages = _positive_int(run_summary.get("messages_total"))
    if messages:
        hint = ""
        threads = _positive_int(run_summary.get("threads_total"))
        if threads:
            hint = f"{format_integer(threads)} threads"
        kpis.append({"label": "Messages", "value": format_integer(messages), "hint": hint})

    duration = _positive(run_summary.get("duration_ms"))
    if duration is not None:
        kpis.append({"label": "Duration", "value": format_duration(duration), "hint": ""})

    if agents and not total_tasks:
        kpis.insert(
            0,
            {
                "label": "Agents",
                "value": format_integer(len(agents)),
                "hint": "",
            },
        )

    cost = _positive(run_summary.get("cost"))
    if cost is not None:
        kpis.append({"label": "Cost", "value": format_number(cost), "hint": ""})
    return kpis


def _build_overview(
    run_summary: dict[str, str],
    agents: Sequence[dict[str, object]],
    teams: Sequence[dict[str, object]],
    models: Sequence[dict[str, object]],
) -> list[str]:
    """Build the run overview section"""
    paragraphs: list[str] = []
    if not run_summary:
        return paragraphs
    workflow = _text(run_summary.get("workflow_name")) or "Analytics"
    started = format_timestamp(run_summary.get("started_at_utc"))
    finished = format_timestamp(run_summary.get("finished_at_utc"))
    duration = _positive(run_summary.get("duration_ms"))
    root_status = _text(run_summary.get("root_task_status"))
    stop_reason = _text(run_summary.get("stop_reason")).replace("_", " ")

    first = f"The {workflow} workflow"
    if started and finished:
        first += f" ran from {started} to {finished}"
    if duration is not None:
        first += f", finishing in {format_duration(duration)}"
    first += "."
    if root_status:
        status_text = "completed successfully" if root_status == "done" else f"ended with status {root_status}"
        first += f" The root task {status_text}."
    if stop_reason:
        first += f" It stopped with reason: {stop_reason}."
    paragraphs.append(first)

    total_tasks = _positive_int(run_summary.get("total_tasks"))
    if total_tasks:
        done = _positive_int(run_summary.get("tasks_done")) or 0
        failed = _positive_int(run_summary.get("tasks_failed")) or 0
        if failed:
            task_sentence = (
                f"{format_integer(done)} of {format_integer(total_tasks)} tasks completed; "
                f"{format_integer(failed)} failed."
            )
        elif done >= total_tasks:
            task_sentence = f"All {plural(total_tasks, 'task')} completed."
        else:
            task_sentence = f"{format_integer(done)} of {format_integer(total_tasks)} tasks completed."
        pending = _positive_int(run_summary.get("tasks_pending"))
        if pending:
            task_sentence += f" {plural(pending, 'task')} remained pending."
        in_progress = _positive_int(run_summary.get("tasks_in_progress"))
        if in_progress:
            task_sentence += f" {plural(in_progress, 'task')} remained in progress."
        paragraphs.append(task_sentence)

    activity_parts: list[str] = []
    requests = _positive_int(run_summary.get("total_requests"))
    if requests:
        activity_parts.append(plural(requests, "request"))
    tool_calls = _positive_int(run_summary.get("total_tool_calls"))
    if tool_calls:
        activity_parts.append(plural(tool_calls, "tool call"))
    total_tokens = _positive_int(run_summary.get("total_tokens"))
    if total_tokens:
        activity_parts.append(f"{format_integer(total_tokens)} tokens")
    agent_count = len(agents)
    team_count = len(teams)
    if agent_count or activity_parts:
        activity = ""
        if agent_count:
            activity = plural(agent_count, "agent")
            if team_count:
                activity += f" across {plural(team_count, 'team')}"
            if activity_parts:
                activity += " handled "
        if activity_parts:
            activity += _join_words(activity_parts)
        if not activity_parts and agent_count:
            activity += " was recorded" if agent_count == 1 else " were recorded"
        paragraphs.append(activity + ".")

    warning_parts: list[str] = []
    request_failures = _positive_int(run_summary.get("request_failures"))
    if request_failures:
        warning_parts.append(plural(request_failures, "request failed", "requests failed"))
    tool_failures = _positive_int(run_summary.get("tool_calls_failed"))
    if tool_failures:
        warning_parts.append(plural(tool_failures, "tool call failed", "tool calls failed"))
    guardrails = _positive_int(run_summary.get("guardrail_events_total"))
    if guardrails:
        guardrail_types: list[str] = []
        for column, label in GUARDRAIL_COUNTER_LABELS.items():
            count = _positive_int(run_summary.get(column))
            if count:
                guardrail_types.append(label.lower())
        sentence = plural(guardrails, "guardrail event")
        if guardrail_types:
            sentence += f" ({', '.join(guardrail_types)})"
        warning_parts.append(sentence)
    if warning_parts:
        paragraphs.append(_join_words(warning_parts, final="and") + ".")

    messages = _positive_int(run_summary.get("messages_total"))
    threads = _positive_int(run_summary.get("threads_total"))
    if messages or threads:
        if messages:
            verb = "was" if messages == 1 else "were"
            communication = f"{plural(messages, 'message')} {verb} exchanged"
            if threads:
                communication += f" across {plural(threads, 'thread')}"
        else:
            communication = f"{plural(threads or 0, 'thread')} were recorded"
        cross_team_ratio = _positive(run_summary.get("cross_team_ratio"))
        if cross_team_ratio is not None:
            if cross_team_ratio >= 0.999:
                communication += "; all communication crossed team boundaries"
            else:
                communication += f"; {format_percent(cross_team_ratio)} crossed team boundaries"
        paragraphs.append(communication + ".")

    if models:
        model_names = [str(model["name"]) for model in models if model.get("name")]
        if model_names:
            paragraphs.append(f"Models used: {', '.join(model_names)}.")

    max_depth = _positive_int(run_summary.get("max_depth_reached"))
    if max_depth:
        paragraphs.append(f"Task delegation reached depth {format_integer(max_depth)}.")
    return paragraphs


def _join_words(parts: Sequence[str], final: str = "and") -> str:
    """Join words with commas and a configurable final conjunction"""
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} {final} {parts[1]}"
    return f"{', '.join(parts[:-1])}, {final} {parts[-1]}"


# ---------------------------------------------------------------------------
# Report assembly and rendering
# ---------------------------------------------------------------------------


def build_report(run_dir: Path) -> dict[str, object]:
    """Load a run directory and build the template context."""

    run_summary_rows = read_csv(run_dir / "run_summary.csv")
    run_summary = run_summary_rows[0] if run_summary_rows else {}
    manifest_rows = read_csv(run_dir / "manifest.csv")
    manifest = manifest_rows[0] if manifest_rows else {}
    agent_rows = read_csv(run_dir / "agent_summary.csv")
    team_rows = read_csv(run_dir / "team_summary.csv")
    model_rows = read_csv(run_dir / "model_summary.csv")
    task_rows = read_csv(run_dir / "tasks.csv")
    turn_rows = read_csv(run_dir / "turns.csv")
    tool_rows = read_csv(run_dir / "tool_calls.csv")
    guardrail_rows = read_csv(run_dir / "guardrail_events.csv")
    message_rows = read_csv(run_dir / "messages.csv")
    thread_rows = read_csv(run_dir / "threads.csv")

    workflow = _text(run_summary.get("workflow_name")) or _text(manifest.get("workflow_name"))
    title = f"{workflow.title()} run summary" if workflow else "Analytics run summary"
    if not run_summary and manifest:
        run_summary = manifest

    agents = _build_agent_reports(agent_rows, tool_rows)
    teams = _build_team_reports(team_rows)
    models = _build_model_reports(model_rows)
    tasks = _build_task_reports(task_rows)
    timeline = _build_timeline(turn_rows)
    tools = _build_tool_reports(tool_rows)
    guardrails = _build_guardrail_report(guardrail_rows)
    communication = _build_communication_report(run_summary, message_rows, thread_rows)

    root_status = _text(run_summary.get("root_task_status"))
    stop_reason = _text(run_summary.get("stop_reason")).replace("_", " ")
    status_label = ""
    if root_status:
        status_label = "Completed" if root_status == "done" else root_status.replace("_", " ").title()
    elif stop_reason:
        status_label = stop_reason.title()

    meta: list[dict[str, str]] = []
    for label, value in (
        ("Run ID", _text(run_summary.get("run_id")) or _text(manifest.get("run_id"))),
        ("Workflow", workflow),
        ("Started", format_timestamp(run_summary.get("started_at_utc"))),
        ("Finished", format_timestamp(run_summary.get("finished_at_utc"))),
        ("Duration", format_duration(run_summary.get("duration_ms"))),
        ("Git commit", _text(manifest.get("git_commit"))[:12]),
    ):
        if value:
            meta.append({"label": label, "value": value})

    source_count = len(list(run_dir.glob("*.csv")))

    return {
        "title": title,
        "status_label": status_label,
        "status_tone": status_tone(root_status or stop_reason),
        "meta": meta,
        "overview": _build_overview(run_summary, agents, teams, models),
        "kpis": _build_kpis(run_summary, agents),
        "agents": agents,
        "tasks": tasks,
        "timeline": timeline,
        "tools": tools,
        "models": models,
        "teams": teams,
        "guardrails": guardrails,
        "communication": communication,
        "source_count": source_count,
    }


def render_run(
    run_dir: str | Path,
    *,
    template_path: str | Path = DEFAULT_TEMPLATE,
    output_name: str = DEFAULT_OUTPUT_NAME,
) -> Path:
    """Render one run directory and return the generated HTML path."""

    run_path = Path(run_dir).expanduser().resolve()
    if not run_path.is_dir():
        raise FileNotFoundError(f"run directory does not exist: {run_path}")
    template_file = Path(template_path).expanduser().resolve()
    if not template_file.is_file():
        raise FileNotFoundError(f"template does not exist: {template_file}")

    environment = Environment(
        loader=FileSystemLoader(str(template_file.parent)),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = environment.get_template(template_file.name)
    report = build_report(run_path)
    html = template.render(report=report)

    output_path = run_path / output_name
    output_path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.", suffix=".tmp", dir=str(output_path.parent)
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            _ = handle.write(html)
        os.replace(temporary_name, output_path)
        try:
            output_path.chmod(0o644)
        except OSError:
            pass
    except BaseException:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
    return output_path


def is_run_directory(path: Path) -> bool:
    """Return whether a path looks like an exported analytics run"""
    return any((path / name).is_file() for name in CANONICAL_TABLES)


def discover_run_directories(paths: Sequence[str] | None) -> list[Path]:
    """Resolve CLI paths to run directories containing analytics CSV files."""

    roots = [Path(path).expanduser() for path in paths] if paths else [DEFAULT_RUNS_DIR]
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        root = root.resolve()
        if root.is_file():
            candidate = root.parent
            candidates = [candidate]
        elif is_run_directory(root):
            candidates = [root]
        elif root.is_dir():
            direct_children = sorted(child for child in root.iterdir() if child.is_dir() and is_run_directory(child))
            if direct_children:
                candidates = direct_children
            else:
                candidates = sorted(marker.parent for marker in root.rglob("run_summary.csv"))
        else:
            raise FileNotFoundError(f"path does not exist: {root}")
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return sorted(found)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for the renderer"""
    parser = argparse.ArgumentParser(description="Render an HTML summary for analytics run CSV exports.")
    _ = parser.add_argument(
        "paths",
        nargs="*",
        help=("Run directories or a directory containing run directories. Defaults to analytics/runs."),
    )
    _ = parser.add_argument(
        "--template",
        default=str(DEFAULT_TEMPLATE),
        help="Jinja2 template to render (default: analytics/summary_template.html.j2)",
    )
    _ = parser.add_argument(
        "--output-name",
        default=DEFAULT_OUTPUT_NAME,
        help="HTML filename written inside each run directory (default: summary.html)",
    )
    _ = parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print errors.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the summary renderer and return a process exit code"""
    args = parse_args(argv)
    try:
        run_directories = discover_run_directories(args.paths)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not run_directories:
        print("error: no analytics run directories found", file=sys.stderr)
        return 1

    for run_dir in run_directories:
        try:
            output_path = render_run(
                run_dir,
                template_path=args.template,
                output_name=args.output_name,
            )
        except (FileNotFoundError, OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if not args.quiet:
            print(f"Rendered {output_path}")

    if not args.quiet:
        print(f"Rendered {len(run_directories)} run summar{'y' if len(run_directories) == 1 else 'ies'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
