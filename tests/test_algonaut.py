"""Tests for Algonaut tools and the in-memory communication layer.

These tests exercise the real tool methods (`index_algonauts`, `send_mail`,
`check_inbox`, `load_thread`, `unload_thread`) and the `Inbox` / `Thread` /
`Message` classes. They intentionally never call `Algonaut.run_sync`, so no
LLM/model/API request is made.

This file was written by AI and reviewed by a human.
"""

from __future__ import annotations

import unittest
from typing import override

from pydantic_ai import ModelMessage, ModelRetry, SystemPromptPart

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


class AlgonautCommunicationTest(unittest.TestCase):
    """Structure: two agents in one team, one agent in another team."""

    @override
    def setUp(self) -> None:
        # `Registry`, `Inbox`, and `Thread` keep class-level shared state -> reset before each new test
        Registry.registry.clear()
        Inbox.all_threads.clear()
        Thread.next_thread_id = 0

        # Not defined in __init__
        self.alice: Algonaut = make_agent("alice", "team1")  # pyright: ignore[reportUninitializedInstanceVariable]
        self.bob: Algonaut = make_agent("bob", "team1")  # pyright: ignore[reportUninitializedInstanceVariable]
        self.eve: Algonaut = make_agent("eve", "team2")  # pyright: ignore[reportUninitializedInstanceVariable]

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
        sender.send_mail(message)
        return message


class IndexAlgonautTests(AlgonautCommunicationTest):
    def test_team_index_hides_self_and_other_teams(self) -> None:
        output: str = self.alice.index_algonauts()

        self.assertIn("bob@team1", output)
        self.assertNotIn("alice@team1", output)
        self.assertNotIn("eve@team2", output)

    def test_all_index_shows_other_teams_but_never_self(self) -> None:
        output: str = self.alice.index_algonauts(all=True)

        self.assertIn("bob@team1", output)
        self.assertIn("eve@team2", output)
        self.assertNotIn("alice@team1", output)

    def test_leads_see_other_leads_without_all(self) -> None:
        lead_team1: Algonaut = make_agent("lead", "team1")
        lead_team2: Algonaut = make_agent("lead", "team2")

        output: str = lead_team1.index_algonauts()

        self.assertIn(lead_team2.id, output)
        self.assertNotIn(lead_team1.id, output)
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
        thread: Thread = Inbox.all_threads[message.thread_id]  # pyright: ignore[reportArgumentType]
        self.assertEqual(len(thread), 1)
        self.assertIs(thread[0], message)

        # Both participants' inboxes should point at the same Thread object
        self.assertIs(self.alice.inbox.get_thread(message.thread_id), thread)  # pyright: ignore[reportArgumentType]
        self.assertIs(self.bob.inbox.get_thread(message.thread_id), thread)  # pyright: ignore[reportArgumentType]
        self.assertEqual(len(self.alice.inbox), 1)
        self.assertEqual(len(self.bob.inbox), 1)

        # A non-participant's inbox shouldn't expose the thread
        self.assertEqual(len(self.eve.inbox), 0)

    def test_sending_the_same_message_twice_does_not_duplicate_it(self) -> None:
        message: Message = Message(recipient_id="bob@team1", subject="hello", content="hi bob")

        self.alice.send_mail(message)
        self.alice.send_mail(message)

        thread: Thread = Inbox.all_threads[message.thread_id]  # pyright: ignore[reportArgumentType]
        self.assertEqual(len(thread), 1)

    def test_reply_appends_to_existing_thread(self) -> None:
        first: Message = self.send_message(self.alice, "bob@team1", subject="hello", content="hi bob")
        thread_id: int | None = first.thread_id

        reply: Message = self.send_message(
            self.bob,
            "alice@team1",
            subject="re: hello",
            content="hi alice",
            thread_id=thread_id,
        )

        self.assertEqual(reply.sender_id, "bob@team1")
        self.assertEqual(reply.thread_id, thread_id)

        thread: Thread = Inbox.all_threads[thread_id]  # pyright: ignore[reportArgumentType]
        self.assertEqual(len(thread), 2)
        self.assertIs(thread[0], first)
        self.assertIs(thread[1], reply)


class CheckInboxTests(AlgonautCommunicationTest):
    def test_check_inbox_shows_only_participating_threads(self) -> None:
        message: Message = self.send_message(self.alice, "bob@team1", subject="hello", content="hi bob")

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
        _ = self.send_message(self.alice, "bob@team1", subject="long", content="x" * 100)

        output: str = self.alice.check_inbox(truncate_limit=10)

        self.assertIn("x" * 9, output)
        self.assertNotIn("x" * 10, output)


class LoadThreadTests(AlgonautCommunicationTest):
    def test_load_and_unload_thread(self) -> None:
        message: Message = self.send_message(self.alice, "bob@team1", subject="hello", content="hi bob")
        thread_id: int | None = message.thread_id

        load_result: Thread = self.alice.load_thread(thread_id)
        self.assertEqual(load_result, "Conversation loaded.")
        # First message will be system prompt
        self.assertEqual(len(self.alice.current_context), 2)
        self.assertEqual(self.alice.current_context[1].conversation_id, str(thread_id))

        unload_result: str = self.alice.unload_thread(thread_id)
        self.assertEqual(unload_result, f"Thread with ID {thread_id} unloaded.")
        self.assertEqual(len(self.alice.current_context), 1)  # Only system prompt should remain
        self.assertIsInstance(self.alice.current_context[0].parts[0], SystemPromptPart)

    def test_load_thread_unknown_id_raises(self) -> None:
        with self.assertRaises(ModelRetry):
            self.alice.load_thread(999)

    def test_load_thread_non_participant_raises(self) -> None:
        message: Message = self.send_message(self.alice, "bob@team1")

        with self.assertRaises(ModelRetry):
            self.eve.load_thread(message.thread_id)


class MessageModelConversionTests(AlgonautCommunicationTest):
    def test_to_model_message_uses_thread_id_and_viewer_formatting(self) -> None:
        message: Message = self.send_message(self.alice, "bob@team1", subject="hello", content="hi bob")

        sender_view: ModelMessage = message.to_model_message(self.alice)
        receiver_view: ModelMessage = message.to_model_message(self.bob)

        self.assertEqual(sender_view.conversation_id, str(message.thread_id))
        self.assertEqual(receiver_view.conversation_id, str(message.thread_id))

        # Pyright doesn't seem to understand that `parts` is available and iterable at runtime
        self.assertNotIn("From:", sender_view.parts[0].content)  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType, reportUnknownMemberType]
        self.assertIn(f"From: {message.sender_id}", receiver_view.parts[0].content)  # pyright: ignore[reportAttributeAccessIssue, reportArgumentType, reportUnknownMemberType]


class ThreadInvariantTests(AlgonautCommunicationTest):
    def test_empty_thread_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _ = Thread([])

    def test_thread_rejects_conflicting_message_ids(self) -> None:
        first: Message = Message(recipient_id="bob@team1", thread_id=1, subject="a", content="a")
        second: Message = Message(recipient_id="bob@team1", thread_id=2, subject="b", content="b")

        with self.assertRaises(ValueError):
            _ = Thread([first, second])

    def test_append_rejects_message_from_another_thread(self) -> None:
        thread: Thread = Thread([Message(recipient_id="bob@team1", subject="a", content="a")])
        foreign: Message = Message(recipient_id="bob@team1", thread_id=999, subject="b", content="b")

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
        message: Message = Message(recipient_id="nobody@nowhere", subject="hello", content="hi")

        with self.assertRaises(ModelRetry):
            self.alice.send_mail(message)


if __name__ == "__main__":
    _ = unittest.main()
