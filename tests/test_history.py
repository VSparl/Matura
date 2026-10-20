"""Tests for thread loading and message-history construction.

These tests never call the real model. `Algonaut.run_sync` is exercised by
patching the underlying `Agent.run_sync`, so we can inspect exactly which
`message_history` would be sent to the provider without making an API request.

This file was written by AI and reviewed by a human.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import Any, override
from unittest.mock import patch

from pydantic_ai import ModelRetry
from pydantic_ai.messages import ModelRequest, ModelResponse, SystemPromptPart, TextPart

from matura.core.algonaut import Algonaut, AlgonautSettings, Inbox, Message, Registry, Thread
from matura.core.orchestrator import Orchestrator


def make_settings() -> AlgonautSettings:
    return AlgonautSettings(
        model_names=["test-model"],
        system_prompt="You are a test assistant.",
    )


def make_agent(role: str, team: str, settings: AlgonautSettings) -> Algonaut:
    return Algonaut(role=role, team=team, description=f"{role} of {team}", settings=settings)


class FakeRunResult:
    """Minimal stand-in for `AgentRunResult` used by `Algonaut.run_sync`."""

    def __init__(self, messages: list[ModelResponse]) -> None:
        self._messages: list[ModelResponse] = messages

    def all_messages(self) -> list[ModelResponse]:
        return self._messages


def has_system_prompt_part(message: Any) -> bool:
    """Whether a `ModelMessage` carries a `SystemPromptPart`."""
    return isinstance(message, ModelRequest) and any(isinstance(part, SystemPromptPart) for part in message.parts)


class HistoryTestBase(unittest.TestCase):
    @override
    def setUp(self) -> None:
        # Shared class-level state is reset before each test.
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.settings = make_settings()
        self.alice = make_agent("alice", "team", self.settings)
        self.bob = make_agent("bob", "team", self.settings)

    def make_thread(
        self,
        sender: Algonaut,
        recipient: Algonaut,
        subject: str = "subject",
        content: str = "content",
    ) -> Thread:
        """Create a real thread by sending a message through `send_mail`."""
        message = Message(recipient_id=recipient.id, subject=subject, content=content)
        sender.send_mail(message)
        return Inbox.all_threads[message.thread_id]


class MessageToModelMessageTests(HistoryTestBase):
    def test_received_message_becomes_plain_model_response(self) -> None:
        message = Message(recipient_id=self.bob.id, subject="hello", content="hi bob")
        message.sender_id = self.alice.id
        message.thread_id = 0

        converted = message.to_model_message(self.bob)

        self.assertIsInstance(converted, ModelResponse)
        self.assertFalse(has_system_prompt_part(converted))
        self.assertEqual(converted.conversation_id, "0")
        self.assertIn("From: alice@team", converted.parts[0].content)

    def test_sent_message_has_no_from_header(self) -> None:
        message = Message(recipient_id=self.bob.id, subject="hello", content="hi bob")
        message.sender_id = self.alice.id
        message.thread_id = 0

        converted = message.to_model_message(self.alice)

        self.assertIsInstance(converted, ModelResponse)
        self.assertNotIn("From:", converted.parts[0].content)


class LoadThreadTests(HistoryTestBase):
    def test_load_thread_appends_thread_without_system_prompt(self) -> None:
        thread = self.make_thread(self.bob, self.alice, subject="hello", content="hi alice")

        result = self.alice.load_thread(thread.id)

        self.assertEqual(result, "Conversation loaded.")
        # First message is system prompt
        self.assertEqual(len(self.alice.current_context), 2)
        self.assertTrue(has_system_prompt_part(self.alice.current_context[0]))

        loaded = self.alice.current_context[1]
        self.assertIsInstance(loaded, ModelResponse)
        self.assertFalse(has_system_prompt_part(loaded))
        self.assertEqual(loaded.conversation_id, str(thread.id))
        self.assertIn("hi alice", loaded.parts[0].content)

    def test_load_thread_history_starts_with_system_prompt(self) -> None:
        thread = self.make_thread(self.bob, self.alice, subject="hello", content="hi alice")

        self.alice.load_thread(thread.id)

        self.assertTrue(has_system_prompt_part(self.alice.current_context[0]))

    def test_load_thread_rejects_non_participant(self) -> None:
        thread = self.make_thread(self.bob, self.alice)
        outsider = make_agent("eve", "other", self.settings)

        with self.assertRaises(ModelRetry):
            outsider.load_thread(thread.id)

    def test_unload_thread_removes_only_that_thread(self) -> None:
        first = self.make_thread(self.bob, self.alice, subject="first", content="first message")
        second = self.make_thread(self.bob, self.alice, subject="second", content="second message")

        self.alice.load_thread(first.id)
        self.alice.load_thread(second.id)
        # First message is system prompt
        self.assertEqual(len(self.alice.current_context), 3)

        result = self.alice.unload_thread(first.id)

        self.assertEqual(result, f"Thread with ID {first.id} unloaded.")
        self.assertEqual(len(self.alice.current_context), 2)
        self.assertEqual(self.alice.current_context[1].conversation_id, str(second.id))


class RunSyncHistoryTests(HistoryTestBase):
    def test_run_sync_defaults_to_current_context(self) -> None:
        original = [ModelResponse(parts=[TextPart(content="old")], timestamp=datetime.now(timezone.utc))]
        self.alice.current_context = original

        captured: dict[str, Any] = {}
        result_messages = [ModelResponse(parts=[TextPart(content="new")], timestamp=datetime.now(timezone.utc))]

        def fake_agent_run(*args: Any, **kwargs: Any) -> FakeRunResult:
            captured.update(kwargs)
            return FakeRunResult(result_messages)

        with (
            patch.object(self.alice, "_get_chat_model", return_value=object()),
            patch.object(self.alice.agent, "run_sync", side_effect=fake_agent_run),
        ):
            _ = self.alice.run_sync("hello")

        # run_sync inserts system prompt as first element
        captured_msg = captured["message_history"]
        self.assertTrue(has_system_prompt_part(captured_msg[0]))
        self.assertIs(captured_msg[1], original[0])

    def test_run_sync_prefers_explicit_message_history(self) -> None:
        explicit = [ModelResponse(parts=[TextPart(content="explicit")], timestamp=datetime.now(timezone.utc))]
        self.alice.current_context = [
            ModelResponse(parts=[TextPart(content="current")], timestamp=datetime.now(timezone.utc))
        ]

        captured: dict[str, Any] = {}

        def fake_agent_run(*args: Any, **kwargs: Any) -> FakeRunResult:
            captured.update(kwargs)
            return FakeRunResult([])

        with (
            patch.object(self.alice, "_get_chat_model", return_value=object()),
            patch.object(self.alice.agent, "run_sync", side_effect=fake_agent_run),
        ):
            _ = self.alice.run_sync("hello", message_history=explicit)

        # run_sync injects system prompt as first message
        captured_msg = captured["message_history"]
        self.assertTrue(has_system_prompt_part(captured_msg[0]))
        self.assertIs(captured_msg[1], explicit[0])

    def test_run_sync_replaces_current_context_with_result_messages(self) -> None:
        result_messages = [ModelResponse(parts=[TextPart(content="new")], timestamp=datetime.now(timezone.utc))]

        with (
            patch.object(self.alice, "_get_chat_model", return_value=object()),
            patch.object(self.alice.agent, "run_sync", return_value=FakeRunResult(result_messages)),
        ):
            _ = self.alice.run_sync("hello")

        self.assertIs(self.alice.current_context, result_messages)


class TaskContextHistoryTests(HistoryTestBase):
    def test_task_context_builds_history_without_system_prompt(self) -> None:
        orchestrator = Orchestrator()
        thread = self.make_thread(self.bob, self.alice, subject="Task #0", content="do the work")
        task = orchestrator.create_task(None, self.alice.id, "do the work")
        task.thread_id = thread.id

        history = orchestrator._task_context(self.alice, task)

        self.assertEqual(len(history), 1)
        self.assertIsInstance(history[0], ModelResponse)
        self.assertFalse(any(has_system_prompt_part(message) for message in history))
        self.assertEqual(history[0].conversation_id, str(thread.id))
        self.assertIn("do the work", history[0].parts[0].content)

    def test_task_context_history_doesnt_include_system_prompt(self) -> None:
        orchestrator = Orchestrator()
        thread = self.make_thread(self.bob, self.alice, subject="Task #0", content="do the work")
        task = orchestrator.create_task(None, self.alice.id, "do the work")
        task.thread_id = thread.id

        history = orchestrator._task_context(self.alice, task)

        self.assertFalse(any(has_system_prompt_part(message) for message in history))

    def test_task_context_is_empty_without_thread(self) -> None:
        orchestrator = Orchestrator()
        task = orchestrator.create_task(None, self.alice.id, "do the work")

        self.assertEqual(orchestrator._task_context(self.alice, task), [])


if __name__ == "__main__":
    _ = unittest.main()
