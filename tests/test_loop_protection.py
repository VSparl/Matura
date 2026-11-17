"""Tests for the loop-protection machinery on `Algonaut`.

Covers three layers:

1. The tool-call circuit breaker (`Algonaut._guard_tool`), which raises a
   `ModelRetry` when a tool is called with identical arguments too often.
2. The reset of its counters between `run_sync` attempts, so that every
   model tier gets a fresh budget.
3. The duplicate-delegation guard in `delegate_task`, which breaks the
   delegate -> complete -> re-delegate ping-pong across turns.

None of these tests call a real model; `run_sync` interactions are
exercised by patching the underlying `Agent.run_sync`.

This file was written by AI and reviewed by a human.
"""

from __future__ import annotations

import inspect
import unittest
from typing import Any, override
from unittest.mock import patch

from pydantic_ai import ModelRetry, UnexpectedModelBehavior

from matura.core.algonaut import Algonaut, AlgonautSettings, Inbox, Registry, Thread
from matura.core.orchestrator import Orchestrator
from matura.core.tasks import Task, TaskStatus


def make_settings(**overrides: Any) -> AlgonautSettings:
    return AlgonautSettings(
        model_names=["test-model"],
        system_prompt="You are a test assistant.",
        **overrides,
    )


def make_agent(
    role: str = "alice", team: str = "team", settings: AlgonautSettings | None = None
) -> Algonaut:
    return Algonaut(
        role=role,
        team=team,
        description=f"{role} of {team}",
        settings=settings or make_settings(),
    )


class FakeRunResult:
    """Minimal stand-in for `AgentRunResult` used by `Algonaut.run_sync`."""

    def __init__(self, messages: list[Any]) -> None:
        self._messages: list[Any] = messages

    def all_messages(self) -> list[Any]:
        return self._messages


class LoopProtectionTestBase(unittest.TestCase):
    """Resets the class-level shared state before each test."""

    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0


class ToolLoopGuardTests(LoopProtectionTestBase):
    """The circuit breaker wraps a tool function and raises `ModelRetry` on excessive repetition."""

    def make_guarded_tool(self, **overrides: Any) -> tuple[Algonaut, Any]:
        """Build an Algonaut and return it together with a guarded dummy tool."""
        agent = make_agent(settings=make_settings(**overrides))

        def tool(value: int = 0) -> str:
            """Dummy tool for loop-guard tests."""
            return f"result-{value}"

        return agent, agent.guard_tool(tool)

    def test_third_identical_consecutive_call_raises(self) -> None:
        _, guarded = self.make_guarded_tool()  # Streak limit defaults to 3

        self.assertEqual(guarded(1), "result-1")
        self.assertEqual(guarded(1), "result-1")

        with self.assertRaises(ModelRetry) as ctx:
            _ = guarded(1)

        # The retry prompt names the offending tool so the model can react
        self.assertIn("`tool`", str(ctx.exception))
        self.assertIn("3 time(s)", str(ctx.exception))

    def test_intervening_call_resets_the_streak(self) -> None:
        _, guarded = self.make_guarded_tool()  # Streak limit 3, total limit 6

        # The streak is broken by a call with different arguments
        _ = guarded(1)
        _ = guarded(1)
        _ = guarded(2)
        _ = guarded(1)
        _ = guarded(1)

        # No streak ever reached 3 and neither key reached the total limit of 6
        self.assertEqual(guarded(2), "result-2")

    def test_total_limit_catches_alternating_ping_pong(self) -> None:
        # Streak limit disabled, so only the total limit of 3 is active
        _, guarded = self.make_guarded_tool(tool_streak_limit=0, tool_total_limit=3)

        _ = guarded(1)
        _ = guarded(2)
        _ = guarded(1)
        _ = guarded(2)

        with self.assertRaises(ModelRetry):
            _ = guarded(1)  # Third call with identical arguments overall

    def test_budget_limits_calls_regardless_of_arguments(self) -> None:
        _, guarded = self.make_guarded_tool(tool_call_budget=3)

        _ = guarded(1)
        _ = guarded(2)
        _ = guarded(3)

        with self.assertRaises(ModelRetry):
            _ = guarded(4)  # Fourth call overall, even though no arguments repeat

    def test_positional_and_keyword_calls_share_the_same_key(self) -> None:
        _, guarded = self.make_guarded_tool(tool_streak_limit=2)

        _ = guarded(1)

        with self.assertRaises(ModelRetry):
            _ = guarded(value=1)  # Same call as guarded(1), just written differently

    def test_zero_limits_disable_the_guard(self) -> None:
        _, guarded = self.make_guarded_tool(
            tool_streak_limit=0, tool_total_limit=0, tool_call_budget=0
        )

        for _ in range(10):
            self.assertEqual(guarded(1), "result-1")

    def test_wrapper_is_transparent(self) -> None:
        _, guarded = self.make_guarded_tool()

        # `functools.wraps` keeps the metadata pydantic-ai derives the tool schema from
        self.assertEqual(guarded.__name__, "tool")
        self.assertEqual(guarded.__doc__, "Dummy tool for loop-guard tests.")
        self.assertEqual(list(inspect.signature(guarded).parameters), ["value"])


class RunSyncResetTests(LoopProtectionTestBase):
    """Every `run_sync` attempt must start with a clean loop-protection budget."""

    def test_counters_are_reset_between_escalation_attempts(self) -> None:
        agent = make_agent(
            settings=AlgonautSettings(
                model_names=["weak", "strong"],
                system_prompt="You are a test assistant.",
            )
        )
        # Simulate leftover counters from an earlier turn
        agent.run_tool_calls = 99
        agent.tool_totals = {"stale": 5}

        budgets_at_attempt: list[int] = []

        def fake_agent_run(*_args: Any, **_kwargs: Any) -> FakeRunResult:
            budgets_at_attempt.append(agent.run_tool_calls)
            if len(budgets_at_attempt) == 1:
                # First (weak) model fails -> `run_sync` escalates to the next tier
                raise UnexpectedModelBehavior("weak model failed")
            return FakeRunResult([])

        with (
            patch.object(agent, "_get_chat_model", return_value=object()),
            patch.object(agent.agent, "run_sync", side_effect=fake_agent_run),
        ):
            _ = agent.run_sync("hello")

        # Both attempts started from a clean slate
        self.assertEqual(budgets_at_attempt, [0, 0])
        self.assertEqual(agent.tool_totals, {})


class DelegateTaskGuardTests(LoopProtectionTestBase):
    """`delegate_task` rejects delegations that duplicate an existing task."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.alice: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "alice", "team1"
        )
        self.bob: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "bob", "team1"
        )
        self.eve: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "eve", "team2"
        )

        self.orchestrator: Orchestrator = Orchestrator()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.root: Task = self.orchestrator.create_task(  # pyright: ignore[reportUninitializedInstanceVariable]
            None, self.alice.id, "root task"
        )
        self.alice.orchestrator = self.orchestrator
        self.alice.current_task_id = self.root.id

    def test_identical_pending_delegation_is_rejected(self) -> None:
        result: str = self.alice.delegate_task(self.bob.id, "review the code")

        self.assertIn("Delegated task #", result)

        with self.assertRaises(ModelRetry) as ctx:
            _ = self.alice.delegate_task(self.bob.id, "review the code")

        self.assertIn("already assigned", str(ctx.exception))
        self.assertIn("pending", str(ctx.exception))

    def test_identical_completed_delegation_reports_result(self) -> None:
        child = self.orchestrator.create_task(
            self.root.id, self.bob.id, "review the code"
        )
        child.status = TaskStatus.DONE
        child.result = "LGTM"

        with self.assertRaises(ModelRetry) as ctx:
            _ = self.alice.delegate_task(self.bob.id, "review the code")

        # The retry prompt hands over the existing result so the model can use it
        self.assertIn("LGTM", str(ctx.exception))

    def test_different_description_or_assignee_is_allowed(self) -> None:
        _ = self.alice.delegate_task(self.bob.id, "review the code")

        # Same assignee but a new description
        _ = self.alice.delegate_task(self.bob.id, "fix the bug")
        # Same description but a different assignee
        result: str = self.alice.delegate_task(self.eve.id, "review the code")

        self.assertIn("Delegated task #", result)


if __name__ == "__main__":
    _ = unittest.main()
