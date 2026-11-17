"""Tests for the analytics recorder, aggregation and CSV contract."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from typing import override
from unittest.mock import patch

from pydantic_ai import ModelRetry, UnexpectedModelBehavior

from matura.analytics import (
    TABLE_FILES,
    AnalyticsAggregator,
    AnalyticsRecorder,
    CsvExporter,
    EventType,
    sanitize_filename_component,
)
from matura.core.algonaut import Algonaut, AlgonautSettings, Inbox, Registry, Thread
from matura.core.orchestrator import Orchestrator


def make_settings() -> AlgonautSettings:
    return AlgonautSettings(model_names=["test-model"], system_prompt="test")


class AnalyticsTestBase(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0


class RecorderTests(AnalyticsTestBase):
    def test_event_ids_are_monotonic_and_context_is_resolved(self) -> None:
        recorder = AnalyticsRecorder(run_id="run-1", auto_export=False)
        _ = recorder.register_agent("ceo@firm", "ceo", "firm")
        _ = recorder.start_run("test")
        turn_id = recorder.start_turn(agent_id="ceo@firm", task_id=7)
        _ = recorder.record_request(
            agent_id="ceo@firm", input_tokens=5, output_tokens=7, success=True
        )
        _ = recorder.finish_turn(turn_id, outcome="done")
        _ = recorder.finish_run(root_task_status="done")

        event_ids = [event.event_id for event in recorder.events]
        self.assertEqual(event_ids, list(range(1, len(event_ids) + 1)))
        request_event = next(
            event
            for event in recorder.events
            if event.event_type == EventType.REQUEST_FINISHED.value
        )
        self.assertEqual(request_event.turn_id, turn_id)
        self.assertEqual(request_event.task_id, 7)
        self.assertEqual(request_event.agent_id, "ceo@firm")

    def test_disabled_recorder_is_a_noop(self) -> None:
        recorder = AnalyticsRecorder(enabled=False)
        _ = recorder.register_agent("a@b", "a", "b")
        _ = recorder.start_run()
        _ = recorder.record_request(input_tokens=1)
        _ = recorder.record_guardrail("AGENT_RUN_ERROR")
        self.assertEqual(recorder.events, [])
        self.assertIsNone(recorder.record_event("foo"))


class AggregationTests(AnalyticsTestBase):
    def make_recorder(self) -> AnalyticsRecorder:
        recorder = AnalyticsRecorder(run_id="run-2", auto_export=False)
        _ = recorder.register_agent("ceo@firm", "ceo", "firm")
        _ = recorder.start_run("test")
        turn_id = recorder.start_turn(agent_id="ceo@firm", task_id=0)
        _ = recorder.record_request(
            agent_id="ceo@firm",
            model_name="m",
            input_tokens=10,
            output_tokens=2,
            total_tokens=12,
            cost="0.01",
        )
        _ = recorder.record_request(
            agent_id="ceo@firm",
            model_name="m",
            success=False,
            error=RuntimeError("boom"),
            input_tokens=3,
        )
        _ = recorder.record_tool_call(
            "read", agent_id="ceo@firm", success=True, args={"path": "a"}
        )
        _ = recorder.record_tool_call(
            "read", agent_id="ceo@firm", success=False, failure_stage="execution"
        )
        _ = recorder.record_tool_call("write", agent_id="ceo@firm", success=True)
        _ = recorder.record_guardrail(
            "TOOL_CALL_BUDGET_EXCEEDED",
            agent_id="ceo@firm",
            tool_name="read",
            threshold=1,
            observed=2,
        )
        _ = recorder.finish_turn(turn_id, outcome="done")
        _ = recorder.finish_run(root_task_status="done")
        return recorder

    def test_required_per_agent_metrics(self) -> None:
        aggregator = AnalyticsAggregator(self.make_recorder())
        summary = aggregator.agent_summary()[0]
        self.assertEqual(summary["requests"], 2)
        self.assertEqual(summary["request_failures"], 1)
        self.assertEqual(summary["tool_calls_attempted"], 3)
        self.assertEqual(summary["tool_calls_succeeded"], 2)
        self.assertEqual(summary["tool_calls_failed"], 1)
        self.assertEqual(summary["distinct_tools_attempted"], 2)
        self.assertEqual(summary["distinct_tools_succeeded"], 2)
        self.assertEqual(summary["guardrail_events_total"], 1)
        self.assertEqual(summary["guardrail_tool_call_budget_exceeded"], 1)
        self.assertEqual(summary["total_tokens"], 15)
        self.assertEqual(summary["cost"], "0.01")

    def test_empty_aggregation_has_zero_valued_run_summary(self) -> None:
        summary = AnalyticsAggregator([]).run_summary()[0]
        self.assertEqual(summary["total_requests"], 0)
        self.assertEqual(summary["total_tool_calls"], 0)
        self.assertEqual(summary["guardrail_events_total"], 0)

    def test_task_depth_is_preserved_in_aggregation(self) -> None:
        recorder = AnalyticsRecorder(run_id="depths", auto_export=False)
        orchestrator = Orchestrator(recorder=recorder)
        root = orchestrator.create_task(None, "ceo@firm", "root")
        child = orchestrator.create_task(root.id, "lead@dev", "child")

        tasks = {
            row["task_id"]: row for row in AnalyticsAggregator(recorder).task_rows()
        }
        self.assertEqual(tasks[root.id]["depth"], 0)
        self.assertEqual(tasks[child.id]["depth"], 1)

    def test_guardrail_csv_has_clean_numeric_fields_and_no_raw_payload(self) -> None:
        recorder = AnalyticsRecorder(run_id="clean-guard", auto_export=False)
        _ = recorder.record_guardrail(
            "REPEATED_TOOL_STREAK",
            message="repeat\nraw validation details",
            threshold=3,
            observed=3,
            agent_id="a@b",
        )
        with tempfile.TemporaryDirectory() as directory:
            run_dir = CsvExporter(Path(directory)).export(recorder)
            with (run_dir / "guardrail_events.csv").open(
                newline="", encoding="utf-8"
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertNotIn("payload_json", rows[0])
            self.assertEqual(rows[0]["threshold"], "3")
            self.assertEqual(rows[0]["observed"], "3")
            self.assertEqual(rows[0]["message"], "repeat")
            request_header = (
                (run_dir / "requests.csv").read_text(encoding="utf-8").splitlines()[0]
            )
            self.assertNotIn("audio", request_header)

    def test_delegation_message_links_to_created_task(self) -> None:
        recorder = AnalyticsRecorder(run_id="links", auto_export=False)
        orchestrator = Orchestrator(recorder=recorder)
        ceo = Algonaut(
            role="ceo",
            team="firm",
            description="ceo",
            settings=make_settings(),
            recorder=recorder,
        )
        lead = Algonaut(
            role="lead",
            team="dev",
            description="lead",
            settings=make_settings(),
            recorder=recorder,
        )
        root = orchestrator.create_task(None, ceo.id, "root")
        ceo.orchestrator = orchestrator
        ceo.current_task_id = root.id
        _ = ceo.delegate_task(lead.id, "child")

        threads = AnalyticsAggregator(recorder).thread_rows()
        self.assertEqual(threads[0]["linked_task_ids"], '["1"]')


class CsvExporterTests(AnalyticsTestBase):
    def make_recorder(self) -> AnalyticsRecorder:
        recorder = AnalyticsRecorder(
            run_id="csv-run", auto_export=False, capture_content=True
        )
        _ = recorder.register_agent("ceo@firm", "ceo", "firm")
        _ = recorder.start_run("test")
        _ = recorder.start_turn(agent_id="ceo@firm", task_id=0)
        _ = recorder.record_request(agent_id="ceo@firm", input_tokens=1, output_tokens=2)
        _ = recorder.finish_turn()
        _ = recorder.finish_run(root_task_status="done")
        return recorder

    def test_every_table_exists_with_the_documented_header(self) -> None:
        recorder = self.make_recorder()
        with tempfile.TemporaryDirectory() as directory:
            run_dir = CsvExporter(Path(directory)).export(recorder)
            for filename, expected_columns in TABLE_FILES.items():
                path = run_dir / filename
                self.assertTrue(path.exists(), filename)
                with path.open(newline="", encoding="utf-8") as handle:
                    header = next(csv.reader(handle))
                self.assertEqual(header, expected_columns, filename)
            self.assertTrue((run_dir / "agents" / "ceo__firm_summary.csv").exists())
            self.assertTrue((run_dir / "agents" / "ceo__firm_turns.csv").exists())

    def test_empty_tables_still_have_headers(self) -> None:
        recorder = AnalyticsRecorder(run_id="empty", auto_export=False)
        with tempfile.TemporaryDirectory() as directory:
            run_dir = CsvExporter(Path(directory)).export(recorder)
            with (run_dir / "requests.csv").open(
                newline="", encoding="utf-8"
            ) as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(rows, [TABLE_FILES["requests.csv"]])

    def test_repeated_export_is_deterministic(self) -> None:
        recorder = self.make_recorder()
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory)
            _ = CsvExporter(run_dir).export(recorder)
            first = {
                path.relative_to(run_dir): path.read_bytes()
                for path in run_dir.rglob("*")
                if path.is_file()
            }
            _ = CsvExporter(run_dir).export(recorder)
            second = {
                path.relative_to(run_dir): path.read_bytes()
                for path in run_dir.rglob("*")
                if path.is_file()
            }
            self.assertEqual(first, second)

    def test_agent_filenames_are_sanitized_and_collision_free(self) -> None:
        self.assertEqual(sanitize_filename_component("ceo@firm"), "ceo__firm")
        self.assertEqual(sanitize_filename_component("a/b"), "a_b")
        recorder = AnalyticsRecorder(run_id="sanitize", auto_export=False)
        _ = recorder.register_agent("a@b", "a", "b")
        _ = recorder.register_agent("a__b", "a", "b")
        with tempfile.TemporaryDirectory() as directory:
            run_dir = CsvExporter(Path(directory)).export(recorder)
            files = {path.name for path in (run_dir / "agents").glob("*_summary.csv")}
            self.assertEqual(len(files), 2)


class GuardrailInstrumentationTests(AnalyticsTestBase):
    def test_tool_budget_records_guardrail_and_failed_tool_attempt(self) -> None:
        recorder = AnalyticsRecorder(run_id="guard", auto_export=False)
        agent = Algonaut(
            role="ceo",
            team="firm",
            description="ceo",
            settings=AlgonautSettings(
                model_names=["test-model"],
                system_prompt="test",
                tool_call_budget=1,
                tool_streak_limit=0,
                tool_total_limit=0,
            ),
            recorder=recorder,
        )

        def tool(value: int) -> int:
            return value

        guarded = agent.guard_tool(tool)
        self.assertEqual(guarded(1), 1)
        with self.assertRaises(ModelRetry):
            _ = guarded(2)

        aggregator = AnalyticsAggregator(recorder)
        self.assertEqual(len(aggregator.guardrail_rows()), 1)
        tool_rows = [
            row for row in aggregator.tool_call_rows() if row["tool_name"] == "tool"
        ]
        self.assertEqual(len(tool_rows), 2)
        self.assertEqual(sum(1 for row in tool_rows if not row["success"]), 1)

    def test_model_escalation_is_recorded(self) -> None:
        recorder = AnalyticsRecorder(run_id="escalation", auto_export=False)
        agent = Algonaut(
            role="ceo",
            team="firm",
            description="ceo",
            settings=AlgonautSettings(
                model_names=["weak", "strong"], system_prompt="test"
            ),
            recorder=recorder,
        )

        class Result:
            def all_messages(self) -> list[object]:
                return []

        calls = 0

        def fake_run(*_args: object, **_kwargs: object) -> Result:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise UnexpectedModelBehavior("weak failed")
            return Result()

        with (
            patch.object(agent, "_get_chat_model", return_value=object()),
            patch.object(agent.agent, "run_sync", side_effect=fake_run),
        ):
            _ = agent.run_sync("hello")

        aggregator = AnalyticsAggregator(recorder)
        self.assertEqual(aggregator.run_summary()[0]["model_escalations"], 1)
        self.assertTrue(aggregator.turn_rows()[0]["model_escalated"])


if __name__ == "__main__":
    _ = unittest.main()
