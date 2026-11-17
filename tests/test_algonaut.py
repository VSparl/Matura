"""Tests for Algonaut tools and the in-memory communication layer.

These tests exercise the real tool methods (`index_algonauts`, `send_mail`,
`check_inbox`, `load_thread`, `unload_thread`) and the `Inbox` / `Thread` /
`Message` classes. They intentionally never call `Algonaut.run_sync`, so no
LLM/model/API request is made.

This file was written by AI and reviewed by a human.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import override

from pydantic_ai import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ModelRetry,
    TextPart,
    ToolReturnPart,
)

from matura.core.algonaut import (
    Algonaut,
    AlgonautSettings,
    Inbox,
    Message,
    Registry,
    Thread,
)

TEST_SETTINGS: AlgonautSettings = AlgonautSettings(
    model_names=["test-model"],
    system_prompt="You are a test assistant.",
)


def make_agent(role: str, team: str, description: str | None = None) -> Algonaut:
    """Create a real `Algonaut` instance without triggering any model calls."""
    return Algonaut(
        role=role,
        team=team,
        description=description or f"{role} of {team}",
        settings=TEST_SETTINGS,
    )


def response_text(response: ModelMessage) -> str:
    """Return the text from a single-part model response."""
    assert isinstance(response, ModelResponse)
    part = response.parts[0]
    assert isinstance(part, TextPart)
    return part.content


class AlgonautCommunicationTest(unittest.TestCase):
    """Structure: two agents in one team, one agent in another team."""

    @override
    def setUp(self) -> None:
        # `Registry`, `Inbox`, and `Thread` keep class-level shared state -> reset before each new test
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        # Not defined in __init__
        self.alice: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "alice", "team1"
        )
        self.bob: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "bob", "team1"
        )
        self.eve: Algonaut = make_agent(  # pyright: ignore[reportUninitializedInstanceVariable]
            "eve", "team2"
        )

    def send_message(
        self,
        sender: Algonaut,
        recipient_id: str,
        subject: str = "subject",
        content: str = "content",
        thread_id: int | None = None,
    ) -> Message:
        """Build a message, send it through `send_mail`, and return it."""
        message: Message = Message(
            recipient_id=recipient_id,
            thread_id=thread_id,
            subject=subject,
            content=content,
        )
        _ = sender.send_mail(message)
        return message


class IndexAlgonautTests(AlgonautCommunicationTest):
    def test_team_index_identifies_self_and_hides_other_teams(self) -> None:
        output: str = self.alice.index_algonauts()

        self.assertIn("bob@team1", output)
        self.assertIn(
            f"{self.alice.id}: {self.alice.description} (this is you)", output
        )
        self.assertNotIn("eve@team2", output)

    def test_all_index_shows_other_teams_and_identifies_self(self) -> None:
        output: str = self.alice.index_algonauts(all=True)

        self.assertIn("bob@team1", output)
        self.assertIn("eve@team2", output)
        self.assertIn(
            f"{self.alice.id}: {self.alice.description} (this is you)", output
        )

    def test_leads_see_other_leads_and_identify_self(self) -> None:
        lead_team1: Algonaut = make_agent("lead", "team1")
        lead_team2: Algonaut = make_agent("lead", "team2")

        output: str = lead_team1.index_algonauts()

        self.assertIn(lead_team2.id, output)
        self.assertIn(
            f"{lead_team1.id}: {lead_team1.description} (this is you)", output
        )
        self.assertNotIn(self.eve.id, output)


class SendMailTests(AlgonautCommunicationTest):
    def test_new_message_creates_one_shared_thread(self) -> None:
        message: Message = self.send_message(
            self.alice,
            "bob@team1",
            subject="hello",
            content="hi bob",
        )

        self.assertEqual(message.sender_id, "alice@team1")
        self.assertIsNotNone(message.thread_id)

        # message.thread_id is not None by now
        thread_id = message.thread_id
        assert thread_id is not None
        thread: Thread = Inbox.all_threads[thread_id]
        self.assertEqual(len(thread), 1)
        self.assertIs(thread[0], message)

        # Both participants' inboxes should point at the same Thread object
        self.assertIs(self.alice.inbox.get_thread(thread_id), thread)
        self.assertIs(self.bob.inbox.get_thread(thread_id), thread)
        self.assertEqual(len(self.alice.inbox), 1)
        self.assertEqual(len(self.bob.inbox), 1)

        # A non-participant's inbox shouldn't expose the thread
        self.assertEqual(len(self.eve.inbox), 0)

    def test_sending_the_same_message_twice_does_not_duplicate_it(self) -> None:
        message: Message = Message(
            recipient_id="bob@team1", subject="hello", content="hi bob"
        )

        _ = self.alice.send_mail(message)
        _ = self.alice.send_mail(message)

        thread_id = message.thread_id
        assert thread_id is not None
        thread: Thread = Inbox.all_threads[thread_id]
        self.assertEqual(len(thread), 1)

    def test_reply_appends_to_existing_thread(self) -> None:
        first: Message = self.send_message(
            self.alice, "bob@team1", subject="hello", content="hi bob"
        )
        thread_id = first.thread_id
        assert thread_id is not None

        reply: Message = self.send_message(
            self.bob,
            "alice@team1",
            subject="re: hello",
            content="hi alice",
            thread_id=thread_id,
        )

        self.assertEqual(reply.sender_id, "bob@team1")
        self.assertEqual(reply.thread_id, thread_id)

        thread: Thread = Inbox.all_threads[thread_id]
        self.assertEqual(len(thread), 2)
        self.assertIs(thread[0], first)
        self.assertIs(thread[1], reply)


class CheckInboxTests(AlgonautCommunicationTest):
    def test_check_inbox_shows_only_participating_threads(self) -> None:
        message: Message = self.send_message(
            self.alice, "bob@team1", subject="hello", content="hi bob"
        )

        alice_view: str = self.alice.check_inbox()
        bob_view: str = self.bob.check_inbox()
        eve_view: str = self.eve.check_inbox()

        self.assertIn(str(message.thread_id), alice_view)
        self.assertIn("Subject: hello", alice_view)
        self.assertIn("alice@team1", alice_view)

        self.assertIn(str(message.thread_id), bob_view)
        self.assertIn("Subject: hello", bob_view)

        self.assertEqual(eve_view.strip(), "")

    def test_check_inbox_truncates_message_preview(self) -> None:
        _ = self.send_message(
            self.alice, "bob@team1", subject="long", content="x" * 100
        )

        output: str = self.alice.check_inbox(truncate_limit=10)

        self.assertIn("x" * 9, output)
        self.assertNotIn("x" * 10, output)


class LoadThreadTests(AlgonautCommunicationTest):
    def test_load_thread_unknown_id_raises(self) -> None:
        with self.assertRaises(ModelRetry):
            _ = self.alice.load_thread(999)

    def test_load_thread_non_participant_raises(self) -> None:
        message: Message = self.send_message(self.alice, "bob@team1")

        thread_id = message.thread_id
        assert thread_id is not None
        with self.assertRaises(ModelRetry):
            _ = self.eve.load_thread(thread_id)

    def test_unload_thread_replaces_tool_call_result(self) -> None:
        # A transcript only enters `current_context` through pydantic-ai's run loop
        # (as the `ToolReturnPart` of the `load_thread` call), so the state after a
        # real run is simulated here instead of calling the tools directly.
        part: ToolReturnPart = ToolReturnPart(
            tool_name="load_thread",
            content="=== Loaded thread 0 (1 message(s)) ===\n\nhi bob\n\n=== End of thread 0 ===",
        )
        self.alice.current_context = [ModelRequest(parts=[part])]

        result: str = self.alice.unload_thread(0)

        self.assertEqual(result, "Transcript of thread 0 unloaded (1 occurrence(s)).")
        assert isinstance(part.content, str)
        self.assertIn("has since been unloaded", part.content)
        self.assertNotIn("=== Loaded thread 0", part.content)
        # The message containing the part stays in the context, only the content is rewritten
        self.assertEqual(len(self.alice.current_context), 1)

    def test_unload_is_idempotent(self) -> None:
        part: ToolReturnPart = ToolReturnPart(
            tool_name="load_thread",
            content="=== Loaded thread 0 (1 message(s)) ===\n\nhi bob\n\n=== End of thread 0 ===",
        )
        self.alice.current_context = [ModelRequest(parts=[part])]
        _ = self.alice.unload_thread(0)

        result: str = self.alice.unload_thread(0)

        # The rewritten placeholder no longer carries the marker, so nothing matches
        self.assertEqual(
            result, "No loaded transcript for thread 0 was found in your context."
        )
        assert isinstance(part.content, str)
        self.assertIn("has since been unloaded", part.content)

    def test_unload_without_loaded_transcript_is_noop(self) -> None:
        response: ModelResponse = ModelResponse(
            parts=[TextPart(content="some response")],
            timestamp=datetime.now(timezone.utc),
        )
        self.alice.current_context = [response]

        result: str = self.alice.unload_thread(999)

        self.assertEqual(
            result, "No loaded transcript for thread 999 was found in your context."
        )
        self.assertEqual(self.alice.current_context, [response])

    def test_unload_leaves_other_threads_and_tools_alone(self) -> None:
        other_thread: ToolReturnPart = ToolReturnPart(
            tool_name="load_thread",
            content="=== Loaded thread 1 (1 message(s)) ===\n\nhi bob\n\n=== End of thread 1 ===",
        )
        other_tool: ToolReturnPart = ToolReturnPart(
            tool_name="check_inbox", content="inbox contents"
        )
        target: ToolReturnPart = ToolReturnPart(
            tool_name="load_thread",
            content="=== Loaded thread 0 (1 message(s)) ===\n\nhi bob\n\n=== End of thread 0 ===",
        )
        self.alice.current_context = [
            ModelRequest(parts=[other_thread]),
            ModelRequest(parts=[other_tool]),
            ModelRequest(parts=[target]),
        ]

        result: str = self.alice.unload_thread(0)

        self.assertEqual(result, "Transcript of thread 0 unloaded (1 occurrence(s)).")
        # Only the matching thread's transcript is rewritten
        assert isinstance(other_thread.content, str)
        assert isinstance(target.content, str)
        self.assertIn("=== Loaded thread 1", other_thread.content)
        self.assertEqual(other_tool.content, "inbox contents")
        self.assertIn("has since been unloaded", target.content)


class MessageModelConversionTests(AlgonautCommunicationTest):
    def test_to_model_message_uses_thread_id_and_viewer_formatting(self) -> None:
        message: Message = self.send_message(
            self.alice, "bob@team1", subject="hello", content="hi bob"
        )

        sender_view: ModelMessage = message.to_model_message(self.alice)
        receiver_view: ModelMessage = message.to_model_message(self.bob)

        # No `conversation_id` is set anymore: pydantic-ai would inherit it as the
        # run's conversation ID and stamp it onto every message of the run
        self.assertIsNone(sender_view.conversation_id)
        self.assertIsNone(receiver_view.conversation_id)

        self.assertNotIn("From:", response_text(sender_view))
        self.assertIn(f"From: {message.sender_id}", response_text(receiver_view))


class ThreadInvariantTests(AlgonautCommunicationTest):
    def test_empty_thread_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _ = Thread([])

    def test_thread_rejects_conflicting_message_ids(self) -> None:
        first: Message = Message(
            recipient_id="bob@team1", thread_id=1, subject="a", content="a"
        )
        second: Message = Message(
            recipient_id="bob@team1", thread_id=2, subject="b", content="b"
        )

        with self.assertRaises(ValueError):
            _ = Thread([first, second])

    def test_append_rejects_message_from_another_thread(self) -> None:
        thread: Thread = Thread(
            [Message(recipient_id="bob@team1", subject="a", content="a")]
        )
        foreign: Message = Message(
            recipient_id="bob@team1", thread_id=999, subject="b", content="b"
        )

        with self.assertRaises(ValueError):
            thread.append(foreign)

    def test_thread_writes_its_id_back_onto_all_messages(self) -> None:
        first: Message = Message(recipient_id="bob@team1", subject="a", content="a")
        second: Message = Message(recipient_id="bob@team1", subject="b", content="b")

        thread: Thread = Thread([first, second])

        self.assertEqual(first.thread_id, thread.id)
        self.assertEqual(second.thread_id, thread.id)


class RegistryErrorTests(AlgonautCommunicationTest):
    def test_send_mail_to_unknown_recipient_raises(self) -> None:
        message: Message = Message(
            recipient_id="nobody@nowhere", subject="hello", content="hi"
        )

        with self.assertRaises(ModelRetry):
            _ = self.alice.send_mail(message)


if __name__ == "__main__":
    _ = unittest.main()
