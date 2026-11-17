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

from pydantic_ai import ModelMessage, ModelRetry
from pydantic_ai.messages import ModelRequest, ModelResponse, SystemPromptPart, TextPart

from matura.core.algonaut import (
    Algonaut,
    AlgonautSettings,
    Inbox,
    Message,
    Registry,
    Thread,
)
from matura.core.orchestrator import Orchestrator


def make_settings() -> AlgonautSettings:
    return AlgonautSettings(
        model_names=["test-model"],
        system_prompt="You are a test assistant.",
    )


def make_agent(role: str, team: str, settings: AlgonautSettings) -> Algonaut:
    return Algonaut(
        role=role, team=team, description=f"{role} of {team}", settings=settings
    )


def response_text(response: ModelMessage) -> str:
    """Return the text from a single-part model response."""
    assert isinstance(response, ModelResponse)
    part = response.parts[0]
    assert isinstance(part, TextPart)
    return part.content


class FakeRunResult:
    """Minimal stand-in for `AgentRunResult` used by `Algonaut.run_sync`."""

    def __init__(self, messages: list[ModelResponse]) -> None:
        self._messages: list[ModelResponse] = messages

    def all_messages(self) -> list[ModelResponse]:
        return self._messages


def has_system_prompt_part(message: Any) -> bool:
    """Whether a `ModelMessage` carries a `SystemPromptPart`."""
    return isinstance(message, ModelRequest) and any(
        isinstance(part, SystemPromptPart) for part in message.parts
    )


class HistoryTestBase(unittest.TestCase):
    @override
    def setUp(self) -> None:
        # Shared class-level state is reset before each test.
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        self.settings: AlgonautSettings = make_settings()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.alice: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "alice", "team", self.settings
        )
        self.bob: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "bob", "team", self.settings
        )

    def make_thread(
        self,
        sender: Algonaut,
        recipient: Algonaut,
        subject: str = "subject",
        content: str = "content",
    ) -> Thread:
        """Create a real thread by sending a message through `send_mail`."""
        message = Message(recipient_id=recipient.id, subject=subject, content=content)
        _ = sender.send_mail(message)
        thread_id = message.thread_id
        assert thread_id is not None
        return Inbox.all_threads[thread_id]


class MessageToModelMessageTests(HistoryTestBase):
    def test_received_message_becomes_plain_model_response(self) -> None:
        message = Message(recipient_id=self.bob.id, subject="hello", content="hi bob")
        message.sender_id = self.alice.id
        message.thread_id = 0

        converted = message.to_model_message(self.bob)

        self.assertIsInstance(converted, ModelResponse)
        self.assertFalse(has_system_prompt_part(converted))
        self.assertIsNone(converted.conversation_id)
        self.assertIn("From: alice@team", response_text(converted))

    def test_sent_message_has_no_from_header(self) -> None:
        message = Message(recipient_id=self.bob.id, subject="hello", content="hi bob")
        message.sender_id = self.alice.id
        message.thread_id = 0

        converted = message.to_model_message(self.alice)

        self.assertIsInstance(converted, ModelResponse)
        self.assertNotIn("From:", response_text(converted))


class ToTranscriptTests(HistoryTestBase):
    def make_message(self) -> Message:
        message = Message(recipient_id=self.bob.id, subject="hello", content="hi bob")
        message.sender_id = self.alice.id
        message.thread_id = 0
        return message

    def test_sender_view_renders_own_message_without_header(self) -> None:
        message = self.make_message()

        text: str = message.to_transcript(self.alice)

        self.assertIn("You:", text)
        self.assertIn("hi bob", text)
        # Own messages carry no sender or subject header
        self.assertNotIn("regarding", text)
        self.assertNotIn("alice@team", text)

    def test_receiver_view_renders_sender_and_subject(self) -> None:
        message = self.make_message()

        text: str = message.to_transcript(self.bob)

        self.assertIn("alice@team", text)
        self.assertIn('regarding "hello"', text)
        self.assertIn("hi bob", text)


class LoadThreadTests(HistoryTestBase):
    def test_load_thread_returns_transcript(self) -> None:
        thread = self.make_thread(
            self.bob, self.alice, subject="hello", content="hi alice"
        )

        result = self.alice.load_thread(thread.id)

        # The transcript is the tool result
        self.assertIn("hi alice", result)
        self.assertIn(f"=== Loaded thread {thread.id} ", result)
        # `current_context` is no longer touched by the tool
        self.assertEqual(self.alice.current_context, [])

    def test_load_thread_rejects_non_participant(self) -> None:
        thread = self.make_thread(self.bob, self.alice)
        outsider = make_agent("eve", "other", self.settings)

        with self.assertRaises(ModelRetry):
            _ = outsider.load_thread(thread.id)


class RunSyncHistoryTests(HistoryTestBase):
    def test_run_sync_defaults_to_current_context(self) -> None:
        original: list[ModelMessage] = [
            ModelResponse(
                parts=[TextPart(content="old")], timestamp=datetime.now(timezone.utc)
            )
        ]
        self.alice.current_context = original

        captured: dict[str, Any] = {}
        result_messages = [
            ModelResponse(
                parts=[TextPart(content="new")], timestamp=datetime.now(timezone.utc)
            )
        ]

        def fake_agent_run(*_args: Any, **kwargs: Any) -> FakeRunResult:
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
        explicit = [
            ModelResponse(
                parts=[TextPart(content="explicit")],
                timestamp=datetime.now(timezone.utc),
            )
        ]
        self.alice.current_context = [
            ModelResponse(
                parts=[TextPart(content="current")],
                timestamp=datetime.now(timezone.utc),
            )
        ]

        captured: dict[str, Any] = {}

        def fake_agent_run(*_args: Any, **kwargs: Any) -> FakeRunResult:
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
        result_messages = [
            ModelResponse(
                parts=[TextPart(content="new")], timestamp=datetime.now(timezone.utc)
            )
        ]

        with (
            patch.object(self.alice, "_get_chat_model", return_value=object()),
            patch.object(
                self.alice.agent,
                "run_sync",
                return_value=FakeRunResult(result_messages),
            ),
        ):
            _ = self.alice.run_sync("hello")

        self.assertIs(self.alice.current_context, result_messages)


class TaskContextHistoryTests(HistoryTestBase):
    def test_task_context_builds_history_without_system_prompt(self) -> None:
        orchestrator = Orchestrator()
        thread = self.make_thread(
            self.bob, self.alice, subject="Task #0", content="do the work"
        )
        task = orchestrator.create_task(None, self.alice.id, "do the work")
        task.thread_id = thread.id

        history = orchestrator.task_context(self.alice, task)

        self.assertEqual(len(history), 1)
        self.assertIsInstance(history[0], ModelResponse)
        self.assertFalse(any(has_system_prompt_part(message) for message in history))
        self.assertIsNone(history[0].conversation_id)
        self.assertIn("do the work", response_text(history[0]))

    def test_task_context_history_doesnt_include_system_prompt(self) -> None:
        orchestrator = Orchestrator()
        thread = self.make_thread(
            self.bob, self.alice, subject="Task #0", content="do the work"
        )
        task = orchestrator.create_task(None, self.alice.id, "do the work")
        task.thread_id = thread.id

        history = orchestrator.task_context(self.alice, task)

        self.assertFalse(any(has_system_prompt_part(message) for message in history))

    def test_task_context_is_empty_without_thread(self) -> None:
        orchestrator = Orchestrator()
        task = orchestrator.create_task(None, self.alice.id, "do the work")

        self.assertEqual(orchestrator.task_context(self.alice, task), [])


if __name__ == "__main__":
    _ = unittest.main()
