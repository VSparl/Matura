"""Tests for the task / orchestration system.

These tests never call the real `Algonaut.run_sync`, so no model request or API
call is made. Instead, turns are simulated by patching `run_sync` on the agent
instances and having the fake turns call the real tool methods (`delegate_task`,
`complete_task`), which is exactly what a connected LLM would do.

This file was written by AI and reviewed by a human.
"""

from __future__ import annotations

import unittest
from collections.abc import Callable
from typing import override
from unittest.mock import patch

from pydantic_ai.messages import ModelResponse

from matura.analytics import AnalyticsRecorder
from matura.core.algonaut import (
    Algonaut,
    AlgonautSettings,
    Inbox,
    Message,
    Registry,
    Thread,
)
from matura.core.orchestrator import Orchestrator
from matura.core.tasks import Task, TaskExecutionEvent, TaskExecutionReason, TaskStatus


def make_settings() -> AlgonautSettings:
    return AlgonautSettings(
        model_names=["test-model"],
        system_prompt="You are a test assistant.",
    )


def make_agent(role: str, team: str, settings: AlgonautSettings) -> Algonaut:
    return Algonaut(
        role=role,
        team=team,
        description=f"{role} of {team}",
        settings=settings,
    )


class FakeTurn:
    """Stands in for `Algonaut.run_sync` and records how the turn was triggered.

    If behaviours are supplied, the next behaviour is executed on each call. This
    simulates an LLM deciding to use `delegate_task` or `complete_task`.
    """

    def __init__(
        self,
        agent: Algonaut,
        calls: list[dict[str, object]],
        behaviours: list[Callable[[], object]] | None = None,
    ) -> None:
        self.agent: Algonaut = agent
        self.calls: list[dict[str, object]] = calls
        self.behaviours: list[Callable[[], object]] = list(behaviours or [])

    def __call__(self, prompt: str, *args: object, **kwargs: object) -> object:
        self.calls.append({"agent": self.agent.id, "prompt": prompt, "kwargs": kwargs})
        if self.behaviours:
            behaviour = self.behaviours.pop(0)
            _ = behaviour()
        return object()


class TaskModelTests(unittest.TestCase):
    def test_task_defaults(self) -> None:
        task = Task(
            id=1, parent_id=None, assignee_id="alice@firm", description="do it", depth=0
        )

        self.assertEqual(task.status, TaskStatus.PENDING)
        self.assertIsNone(task.result)
        self.assertIsNone(task.thread_id)

    def test_task_status_values(self) -> None:
        self.assertEqual(TaskStatus.PENDING.value, "pending")
        self.assertEqual(TaskStatus.IN_PROGRESS.value, "in_progress")
        self.assertEqual(TaskStatus.DONE.value, "done")
        self.assertEqual(TaskStatus.FAILED.value, "failed")


class TaskCreationTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

    def test_create_task_assigns_incrementing_ids_and_depth(self) -> None:
        orchestrator = Orchestrator()

        root = orchestrator.create_task(None, "ceo@firm", "top task")
        child = orchestrator.create_task(root.id, "lead@dev", "child task")

        self.assertEqual(root.id, 0)
        self.assertEqual(root.depth, 0)
        self.assertIsNone(root.parent_id)
        self.assertEqual(child.id, 1)
        self.assertEqual(child.depth, 1)
        self.assertEqual(child.parent_id, 0)
        self.assertIs(orchestrator.tasks[0], root)
        self.assertIs(orchestrator.tasks[1], child)

    def test_create_task_enforces_max_depth(self) -> None:
        orchestrator = Orchestrator(max_depth=1)

        root = orchestrator.create_task(None, "ceo@firm", "top")
        child = orchestrator.create_task(root.id, "lead@dev", "middle")

        with self.assertRaises(ValueError):
            _ = orchestrator.create_task(child.id, "coder@dev", "too deep")

    def test_init_creates_root_task_and_first_event(self) -> None:
        orchestrator = Orchestrator()
        orchestrator.init("ceo@firm", "top task")

        self.assertEqual(orchestrator.root_task_id, 0)
        self.assertEqual(orchestrator.tasks[0].assignee_id, "ceo@firm")
        self.assertEqual(orchestrator.tasks[0].status, TaskStatus.PENDING)
        self.assertEqual(
            orchestrator.queue,
            [TaskExecutionEvent(task_id=0, reason=TaskExecutionReason.NEW_TASK)],
        )


class OrchestratorTurnTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.settings: AlgonautSettings = make_settings()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.ceo: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "ceo", "firm", self.settings
        )
        self.lead: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "lead", "dev", self.settings
        )
        self.coder: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "coder", "dev", self.settings
        )

    def test_turn_prompt_depends_on_reason(self) -> None:
        orchestrator = Orchestrator()
        task = Task(
            id=0,
            parent_id=None,
            assignee_id="coder@dev",
            description="write tests",
            depth=0,
        )

        new_task_prompt = orchestrator._generate_turn_prompt(
            task, TaskExecutionReason.NEW_TASK
        )
        child_done_prompt = orchestrator._generate_turn_prompt(
            task, TaskExecutionReason.CHILD_DONE
        )
        child_failed_prompt = orchestrator._generate_turn_prompt(
            task, TaskExecutionReason.CHILD_FAILED
        )

        self.assertIn("write tests", new_task_prompt)
        self.assertIn("delegate_task", new_task_prompt)
        self.assertIn("complete_task", new_task_prompt)
        self.assertIn("subtask", child_done_prompt)
        self.assertIn("failed", child_failed_prompt)

    def test_run_agent_turn_triggers_run_sync_with_task_context(self) -> None:
        orchestrator = Orchestrator()
        task = orchestrator.create_task(None, self.coder.id, "write tests")

        # Give the task a thread so we can verify it is loaded as message history.
        message = Message(
            recipient_id=self.coder.id, subject="Task #0", content="write tests"
        )
        message.sender_id = self.ceo.id
        self.coder.inbox.add_message(message)
        task.thread_id = message.thread_id

        orchestrator.root_task_id = task.id
        orchestrator.queue.append(
            TaskExecutionEvent(task_id=task.id, reason=TaskExecutionReason.NEW_TASK)
        )

        calls: list[dict[str, object]] = []
        fake_turn = FakeTurn(self.coder, calls)

        with patch.object(self.coder, "run_sync", side_effect=fake_turn):
            _ = orchestrator.run()

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["agent"], self.coder.id)

        prompt = calls[0]["prompt"]
        assert isinstance(prompt, str)
        self.assertIn("write tests", prompt)
        self.assertIn("delegate_task", prompt)

        kwargs = calls[0]["kwargs"]
        assert isinstance(kwargs, dict)
        raw_history = kwargs["message_history"]
        assert isinstance(raw_history, list)
        history: list[ModelResponse] = []
        for message in raw_history:
            assert isinstance(message, ModelResponse)
            history.append(message)
        self.assertEqual(len(history), 1)
        self.assertIsNone(history[0].conversation_id)

    def test_none_run_result_marks_task_failed(self) -> None:
        orchestrator = Orchestrator()
        task = orchestrator.create_task(None, self.coder.id, "will fail")
        orchestrator.root_task_id = task.id
        orchestrator.queue.append(
            TaskExecutionEvent(task_id=task.id, reason=TaskExecutionReason.NEW_TASK)
        )

        with patch.object(self.coder, "run_sync", return_value=None):
            _ = orchestrator.run()

        self.assertEqual(task.status, TaskStatus.FAILED)
        self.assertEqual(task.result, "agent returned no response")

    def test_failed_task_enqueues_parent_with_failure_reason(self) -> None:
        orchestrator = Orchestrator(max_events=1)
        root = orchestrator.create_task(None, self.ceo.id, "top")
        child = orchestrator.create_task(root.id, self.coder.id, "will fail")
        orchestrator.root_task_id = root.id

        with patch.object(self.coder, "run_sync", return_value=None):
            _ = orchestrator.run()

        self.assertEqual(child.status, TaskStatus.FAILED)
        self.assertEqual(
            orchestrator.queue,
            [
                TaskExecutionEvent(
                    task_id=root.id, reason=TaskExecutionReason.CHILD_FAILED
                )
            ],
        )


class TaskToolTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.settings: AlgonautSettings = make_settings()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.ceo: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "ceo", "firm", self.settings
        )
        self.coder: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "coder", "dev", self.settings
        )

    def _active_agent(
        self, agent: Algonaut, orchestrator: Orchestrator, task: Task
    ) -> Algonaut:
        agent.orchestrator = orchestrator
        agent.current_task_id = task.id
        return agent

    def test_delegate_task_creates_child_task_and_thread(self) -> None:
        orchestrator = Orchestrator()
        root = orchestrator.create_task(None, self.ceo.id, "top task")
        _ = self._active_agent(self.ceo, orchestrator, root)

        result = self.ceo.delegate_task(self.coder.id, "write the code")

        self.assertEqual(orchestrator.tasks[0], root)
        self.assertEqual(len(orchestrator.tasks), 2)

        child = orchestrator.tasks[1]
        self.assertEqual(child.parent_id, root.id)
        self.assertEqual(child.assignee_id, self.coder.id)
        self.assertEqual(child.description, "write the code")
        self.assertEqual(child.depth, 1)
        self.assertIsNotNone(child.thread_id)
        self.assertEqual(result, "Delegated task #1 to coder@dev.")

        child_thread_id = child.thread_id
        assert child_thread_id is not None
        thread = Inbox.all_threads[child_thread_id]
        self.assertEqual(thread[0].content, "write the code")

    def test_delegate_task_enqueues_child_event(self) -> None:
        orchestrator = Orchestrator()
        root = orchestrator.create_task(None, self.ceo.id, "top task")
        _ = self._active_agent(self.ceo, orchestrator, root)

        _ = self.ceo.delegate_task(self.coder.id, "write the code")

        self.assertEqual(
            orchestrator.queue,
            [TaskExecutionEvent(task_id=1, reason=TaskExecutionReason.NEW_TASK)],
        )

    def test_complete_task_marks_done_and_notifies_parent(self) -> None:
        orchestrator = Orchestrator()
        root = orchestrator.create_task(None, self.ceo.id, "top task")
        child = orchestrator.create_task(root.id, self.coder.id, "write the code")
        _ = self._active_agent(self.coder, orchestrator, child)

        result = self.coder.complete_task("code written and tested")

        self.assertEqual(
            result,
            "Task marked as complete. Respond with a succinct summary of what was done. Not more than 5 sentences.",
        )
        self.assertEqual(child.status, TaskStatus.DONE)
        self.assertEqual(child.result, "code written and tested")

        self.assertEqual(len(self.ceo.inbox), 1)
        _, completion_thread = next(iter(self.ceo.inbox))
        self.assertEqual(completion_thread[-1].content, "code written and tested")

    def test_tools_refuse_to_run_outside_active_turn(self) -> None:
        self.assertIsNone(self.ceo.orchestrator)
        self.assertIsNone(self.ceo.current_task_id)

        self.assertEqual(
            self.ceo.delegate_task(self.coder.id, "write the code"),
            "Cannot delegate outside of an active run.",
        )
        self.assertEqual(
            self.ceo.complete_task("finished"),
            "Cannot complete a task outside of an active run.",
        )


class OrchestrationFlowTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.settings: AlgonautSettings = make_settings()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.ceo: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "ceo", "firm", self.settings
        )
        self.lead: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "lead", "dev", self.settings
        )
        self.coder: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "coder", "dev", self.settings
        )

    def test_full_delegation_flow_visits_every_agent(self) -> None:
        orchestrator = Orchestrator()
        orchestrator.init(self.ceo.id, "ship the product")

        calls: list[dict[str, object]] = []

        ceo_turn = FakeTurn(
            self.ceo,
            calls,
            behaviours=[
                lambda: self.ceo.delegate_task(self.lead.id, "build it"),
                lambda: self.ceo.complete_task("product shipped"),
            ],
        )
        lead_turn = FakeTurn(
            self.lead,
            calls,
            behaviours=[
                lambda: self.lead.delegate_task(self.coder.id, "write the code"),
                lambda: self.lead.complete_task("code is ready"),
            ],
        )
        coder_turn = FakeTurn(
            self.coder,
            calls,
            behaviours=[lambda: self.coder.complete_task("code written")],
        )

        with (
            patch.object(self.ceo, "run_sync", side_effect=ceo_turn),
            patch.object(self.lead, "run_sync", side_effect=lead_turn),
            patch.object(self.coder, "run_sync", side_effect=coder_turn),
        ):
            result = orchestrator.run()

        self.assertEqual(result.id, 0)
        self.assertEqual(result.status, TaskStatus.DONE)
        self.assertEqual(result.result, "product shipped")

        self.assertEqual(len(orchestrator.tasks), 3)
        self.assertEqual(orchestrator.tasks[1].status, TaskStatus.DONE)
        self.assertEqual(orchestrator.tasks[2].status, TaskStatus.DONE)

        self.assertEqual(
            [call["agent"] for call in calls],
            [self.ceo.id, self.lead.id, self.coder.id, self.lead.id, self.ceo.id],
        )

    def test_successful_turn_does_not_auto_complete_task(self) -> None:
        # Limit the loop to a single turn: this test only observes the CEO's
        # delegation turn and must not run the (unpatched) child agent.
        orchestrator = Orchestrator(max_events=1)
        orchestrator.init(self.ceo.id, "top task")

        calls: list[dict[str, object]] = []
        # The CEO delegates, but never calls `complete_task` in this turn.
        ceo_turn = FakeTurn(
            self.ceo,
            calls,
            behaviours=[lambda: self.ceo.delegate_task(self.lead.id, "build it")],
        )

        with patch.object(self.ceo, "run_sync", side_effect=ceo_turn):
            _ = orchestrator.run()

        # A turn that only delegates should leave the parent task unfinished.
        self.assertNotEqual(orchestrator.tasks[0].status, TaskStatus.DONE)

    def test_max_events_stops_the_loop(self) -> None:
        recorder = AnalyticsRecorder(auto_export=False)
        orchestrator = Orchestrator(
            max_events=1,
            recorder=recorder,
            export_analytics=False,
        )
        orchestrator.init(self.ceo.id, "top task")

        calls: list[dict[str, object]] = []
        ceo_turn = FakeTurn(
            self.ceo,
            calls,
            behaviours=[lambda: self.ceo.delegate_task(self.lead.id, "build it")],
        )

        with patch.object(self.ceo, "run_sync", side_effect=ceo_turn):
            result = orchestrator.run()

        self.assertEqual(len(calls), 1)
        self.assertIs(result, orchestrator.tasks[0])
        self.assertTrue(orchestrator._max_events_reached)
        self.assertEqual(recorder.run_record.stop_reason, "max_events")
        self.assertTrue(recorder.run_record.max_events_reached)

    def test_unlimited_events_runs_until_root_task_completes(self) -> None:
        recorder = AnalyticsRecorder(auto_export=False)
        orchestrator = Orchestrator(
            max_events=None,
            recorder=recorder,
            export_analytics=False,
        )
        orchestrator.init(self.ceo.id, "top task")

        calls: list[dict[str, object]] = []
        ceo_turn = FakeTurn(
            self.ceo,
            calls,
            behaviours=[
                lambda: self.ceo.delegate_task(self.lead.id, "build it"),
                lambda: self.ceo.complete_task("root complete"),
            ],
        )
        lead_turn = FakeTurn(
            self.lead,
            calls,
            behaviours=[lambda: self.lead.complete_task("child complete")],
        )

        with (
            patch.object(self.ceo, "run_sync", side_effect=ceo_turn),
            patch.object(self.lead, "run_sync", side_effect=lead_turn),
        ):
            result = orchestrator.run()

        self.assertEqual(len(calls), 3)
        self.assertEqual(result.status, TaskStatus.DONE)
        self.assertFalse(orchestrator._max_events_reached)
        self.assertEqual(recorder.run_record.stop_reason, "queue_empty")
        self.assertFalse(recorder.run_record.max_events_reached)


if __name__ == "__main__":
    _ = unittest.main()
