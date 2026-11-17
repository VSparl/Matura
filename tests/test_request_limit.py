"""Regression tests for request-limit handling.

`complete_task` is an output tool so that a completion on the last allowed
model request ends the run immediately. If it were a regular function tool,
pydantic-ai would request another model turn to consume the tool result and
raise ``UsageLimitExceeded`` even though the task was already done.

This file was written by AI.
"""

from __future__ import annotations

import unittest
from typing import override
from unittest.mock import patch

from pydantic_ai import UsageLimits
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models.test import TestModel

from matura.core.algonaut import Algonaut, AlgonautSettings, Inbox, Registry, Thread
from matura.core.orchestrator import Orchestrator
from matura.core.tasks import TaskStatus


class RequestLimitCompletionTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.agent: Algonaut = Algonaut(  # pyright: ignore[reportUninitializedInstanceVariable]
            role="ceo",
            team="ceo",
            description="test CEO",
            settings=AlgonautSettings(
                model_names=["test-model"],
                system_prompt="You are a test assistant.",
            ),
        )

    def test_complete_task_on_last_request_ends_run_without_usage_error(self) -> None:
        orchestrator = Orchestrator()
        orchestrator.init(self.agent.id, "finish this task")

        # The test model calls the output tool immediately instead of first
        # exercising every regular function tool.
        test_model = TestModel(
            call_tools=[], custom_output_args={"summary": "finished"}
        )
        with (
            patch.object(self.agent, "_get_chat_model", return_value=test_model),
            patch.object(Algonaut, "_usage_limits", UsageLimits(request_limit=1)),
        ):
            result = orchestrator.run()

        self.assertEqual(result.status, TaskStatus.DONE)
        self.assertEqual(result.result, "finished")
        self.assertEqual(self.agent.usage.requests, 1)

    def test_orchestrator_accepts_done_task_when_limit_is_raised_late(self) -> None:
        orchestrator = Orchestrator()
        orchestrator.init(self.agent.id, "finish this task")

        def complete_then_exceed_limit(_prompt: str, **_kwargs: object) -> object:
            # Simulate an agent integration that completes the task in its last
            # request, but then attempts one more request before returning.
            _ = self.agent.complete_task("finished despite late limit")
            raise UsageLimitExceeded(
                "The next request would exceed the request_limit of 1"
            )

        with patch.object(
            self.agent, "run_sync", side_effect=complete_then_exceed_limit
        ):
            result = orchestrator.run()

        self.assertEqual(result.status, TaskStatus.DONE)
        self.assertEqual(result.result, "finished despite late limit")
        self.assertIsNone(self.agent.orchestrator)
        self.assertIsNone(self.agent.current_task_id)


if __name__ == "__main__":
    _ = unittest.main()
