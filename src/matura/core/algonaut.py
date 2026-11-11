"""Define `Algonaut` agents and everything related to it.

Here, the `Algonaut` class is defined, which adds custom implementations on top
of Pydantic AI's existing `Agent` class.

Parts of this file have been written using AI tools.
Each component that has been written by AI is marked as such in a comment.
"""

from __future__ import annotations

import functools
import inspect
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, override

import jinja2
from httpx import AsyncClient
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import (
    Agent,
    AgentCapability,
    AgentRunResult,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ModelRetry,
    ModelSettings,
    RunContext,
    RunUsage,
    SystemPromptPart,
    TextPart,
    ToolDefinition,
    ToolOutput,
    ToolReturnPart,
    UnexpectedModelBehavior,
    UsageLimits,
    UserPromptPart,
)
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.litellm import LiteLLMProvider

from matura.core.setup import logger, settings
from matura.core.tasks import TaskStatus

# ===========
# | Helpers |
# ===========
CUSTOM_REQUEST_HEADERS: dict[str, str] = {"x-litellm-session-id": str(uuid.uuid4())}


def get_system_prompt(prompt: str | os.PathLike[str], jinja_args: dict[str, str]) -> str:
    """Load the system prompt as a Jinja template.

    `prompt` may be a string containing the template itself or a path to a template file.
        symlinks will be respected when searching for the file.

    `jinja_args` is the dictionary mapping the keys in the template to their values.
        Undefined keys in the template are resolved to empty strings, unused keys
        in the dictionary are ignored.
    """
    # Default system prompt
    default_prompt: str = "You are a helpful assistant."

    if isinstance(prompt, os.PathLike):
        # Prompt is found in a file -> prepend base directory
        path = Path(settings.SYSTEM_PROMPT_BASE, prompt)
        if path.exists():
            # File found
            logger.debug("Found system prompt file at %s", prompt)
            content = path.read_text()
        else:
            # File not found
            logger.error("File at %s not found. Reverting to default system prompt.", prompt)
            return default_prompt

    else:
        # Prompt is a direct string
        content = prompt

    # Render Jinja template
    rendered: str = jinja2.Environment().from_string(content).render(**jinja_args)
    logger.debug("Rendered system prompt")
    return rendered


def register_tools(instance: Any) -> None:
    """Scan a class instance of any type for functions marked as tools and attach
    them to `cls.querier.agent`.
    """  # AI was used to implement the tool guard decorator
    algonaut: Algonaut | None = getattr(instance, "querier", None)
    if not algonaut:
        raise ValueError("Algonaut instance must have a 'querier' attribute.")

    for attr_name in dir(instance):  # Go through all class attributes
        attr = getattr(instance, attr_name)
        if callable(attr) and getattr(attr, "_is_tool", False):  # Check for function with "_is_tool" attribute
            guarded: Any = algonaut.guard_tool(attr)  # Attach the loop-protection circuit breaker
            _ = algonaut.agent.tool_plain(retries=3)(guarded)  # Apply decorator with kwargs to function
            logger.debug("Registered tool %s to %s", attr.__name__, algonaut.id)


def mark_as_tool(func: Any) -> Any:
    """Decorator that marks a function as a tool to be registered to the `Algonaut`
    instance upon initialisation."""
    func._is_tool = True  # Mark function using attribute
    logger.debug("%s was marked as an agent tool", func.__name__)
    return func


# ============
# | Algonaut |
# ============
class Algonaut:
    """The Algonaut, the core agent of the system.

    This class initialises Pydantic AI's `Agent` class and keeps track of things
    like which model to use, or history management.

    Additional arguments besides the AlgonautSettings will be passed to
    `pydantic_ai.Agent()` directly.
    """

    # Cache models and provider at class level so they don't recreate connections
    _models: dict[str, OpenAIChatModel] = {}
    _provider: LiteLLMProvider | None = None
    _usage_limits: UsageLimits = UsageLimits(request_limit=settings.MAX_REQUESTS_PER_RUN)

    def __init__(
        self,
        role: str,
        team: str,
        description: str,
        settings: AlgonautSettings,
        **kwargs: Any,
    ) -> None:
        # Communication
        self.role: str = role
        self.team: str = team
        self.id: str = f"{self.role}@{self.team}"
        self.description: str = description
        self.inbox: Inbox = Inbox(self)
        self.current_context: list[ModelMessage] = []
        self._registry: Registry = Registry(self)

        # Tasks
        self.orchestrator: Any = None  # Typed as Any to prevent import loop
        self.current_task_id: int | None = None

        # Agent config
        self.settings: AlgonautSettings = settings
        self.system_prompt: str = get_system_prompt(self.settings.system_prompt, self.settings.jinja_args)
        # Add request limit capability
        caps: list[AgentCapability] = kwargs.pop("capabilities", [])
        if not any(isinstance(c, WrapUpNearRequestLimit) for c in caps):
            caps.append(WrapUpNearRequestLimit())
        # `complete_task` is the only output tool -> terminate the run instead of returning result to the LLM
        output_type: Any = kwargs.pop(
            "output_type", [str, ToolOutput(self.complete_task, name="complete_task")]
        )
        self.agent: Agent = Agent(
            **kwargs,
            system_prompt=self.system_prompt,
            model_settings=self.settings.llm_settings,
            retries=3,
            capabilities=caps,
            output_type=output_type,
        )
        self.usage: RunUsage = RunUsage()
        self.model_index: int = 0

        # Loop protection (reset at the start of every `run_sync` attempt)
        self._tool_totals: dict[str, int] = {}
        self._tool_streaks: dict[str, int] = {}
        self._last_tool_key: str | None = None
        self._run_tool_calls: int = 0

        # Tools
        self.querier: Algonaut = self  # For compatibility with tool registration
        register_tools(self)

        logger.debug("Finished initialising %s: %s", self.id, self.description)

    @classmethod
    def _get_chat_model(cls, model_name: str) -> OpenAIChatModel:
        """Get the OpenAIChatModel associated with the model name string"""
        if model_name not in cls._models:
            logger.debug("Initialising chat model [%s]", model_name)
            cls._models[model_name] = OpenAIChatModel(
                model_name=model_name,
                provider=cls._get_provider(),
            )

        return cls._models[model_name]

    @classmethod
    def _get_provider(cls) -> LiteLLMProvider:
        """Lazily load provider so Pydantic has time to resolve env vars"""
        if cls._provider is None:
            http_client: AsyncClient = AsyncClient(headers=CUSTOM_REQUEST_HEADERS)
            logger.info(
                "Initialised HTTP client with `x-litellm-session-id` of `%s`",
                CUSTOM_REQUEST_HEADERS["x-litellm-session-id"],
            )
            cls._provider = LiteLLMProvider(
                api_base=settings.LITELLM_API_BASE,
                api_key=settings.LITELLM_API_KEY.get_secret_value(),
                http_client=http_client,
            )
            logger.debug("Registered LiteLLM provider at %s", settings.LITELLM_API_BASE)
        return cls._provider

    @property
    def _current_model_string(self) -> str:
        """Name of the model that should be used for the current task."""
        return self.settings.model_names[self.model_index]

    def run_sync(
        self,
        prompt: str,
        reset_after_escalation: bool = False,
        *args: Any,
        **kwargs: Any,
    ) -> AgentRunResult | None:
        """Run the prompt, escalating to more advanced models if necessary.

        reset_after_escalation: bool (default=False) - Whether the model tier should be
            reset to the lowest tier after a successful response
        """
        # Inject message history, but make it overwriteable
        kwargs.setdefault("message_history", self.current_context)
        kwargs["message_history"] = self.ensure_system_prompt(kwargs["message_history"])
        # Inject usage limits
        kwargs.setdefault("usage_limits", Algonaut._usage_limits)

        for i in range(self.model_index, len(self.settings.model_names)):
            # If we've reached another loop, bump the model skill level
            self.model_index = i

            # Loop protection -> every attempt (meaning also every model tier) starts with a clean slate
            self._reset_loop_protection()

            # Fresh usage for keeping track of request limits
            this_run_usage: RunUsage = RunUsage()
            try:
                logger.debug("Sending request to model [%s]", self._current_model_string)
                result = self.agent.run_sync(
                    *args,
                    **kwargs,
                    usage=this_run_usage,
                    user_prompt=prompt,
                    model=self._get_chat_model(self._current_model_string),
                )
                # `all_messages` includes mock tool call responses from structured output
                self.current_context = result.all_messages()
                if reset_after_escalation:
                    # Reset model complexity because the request succeeded
                    self.model_index = 0
                return result

            except UnexpectedModelBehavior:
                logger.warning("Model [%s] failed. Escalating...", self._current_model_string)
                if i == len(self.settings.model_names) - 1:
                    # Exhausted all options
                    logger.error("No more models left to escalate")
                    raise  # Re-raise the error, we can't do anything about it now

            finally:
                # Append run-specific usage to global usage, regardless of success
                self.usage += this_run_usage

    def ensure_system_prompt(self, messages: list[ModelMessage]) -> list[ModelMessage]:
        """Make sure the system prompt is present at the start of the message list."""
        if (
            messages
            and isinstance(messages[0], ModelRequest)
            and any(isinstance(part, SystemPromptPart) for part in messages[0].parts)
        ):
            # System prompt already present
            return messages

        # Prepend system prompt to message list
        result = [ModelRequest(parts=[SystemPromptPart(self.system_prompt)]), *messages]
        logger.debug("Prepended system prompt to message list")
        return result

    def _reset_loop_protection(self) -> None:
        """Reset the per-run loop-protection counters.

        Called at the start of every `run_sync` attempt so that each model tier
        gets its own budget instead of inheriting the previous attempt's counts.
        """  # This function was written by AI.
        self._tool_totals.clear()
        self._tool_streaks.clear()
        self._last_tool_key = None
        self._run_tool_calls = 0

    def guard_tool(self, func: Any) -> Any:
        """Wrap a tool function with a repeated-identical-call circuit breaker.

        The wrapper counts how often a tool is called with identical arguments
        in one run and raises a `ModelRetry` once the limit set in
        `AlgonautSettings` is exceeded. The `ModelRetry` re-prompts the model to
        change its approach. If the model keeps looping, pydantic-ai's retry
        budget (`retries=3` in `register_tools`) is exhausted, which surfaces as
        `UnexpectedModelBehavior` and triggers the normal model escalation in
        `run_sync`.

        `functools.wraps` makes the wrapper transparent: pydantic-ai builds the
        tool schema via `inspect.signature`, which follows the `__wrapped__`
        attribute, so tool name, docstring and parameters of the original
        function remain unchanged.
        """  # This function was written by AI and modified by a human.
        signature: inspect.Signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Hard budget over all calls regardless of arguments: catches runaway
            # loops that never repeat an identical call.
            self._run_tool_calls += 1
            if self.settings.tool_call_budget and self._run_tool_calls > self.settings.tool_call_budget:
                raise ModelRetry(
                    f"You have exceeded the tool call budget of {self.settings.tool_call_budget} "
                    "calls for this turn. Wrap up now and report your current best result."
                )

            # Canonicalise the call into a (parameter name -> value) mapping so that
            # positional and keyword invocations of the same call produce the same key.
            try:
                bound: inspect.BoundArguments = signature.bind(*args, **kwargs)
                bound.apply_defaults()
                key: str = f"{func.__name__}|{sorted(bound.arguments.items())!r}"
            except TypeError:
                # Binding fails for exotic signatures (e.g. **kwargs-only tools)
                key = f"{func.__name__}|{args!r}|{sorted(kwargs.items())!r}"

            # Streak = identical calls back to back -> catches the loop of one
            # tool call repeated over and over (even if the tool call is valid).
            # Total = identical calls with any spacing -> catches alternating
            # ping-pong patterns.

            # Save state for next tool call
            total: int = self._tool_totals.get(key, 0) + 1
            streak: int = self._tool_streaks.get(key, 0) + 1 if key == self._last_tool_key else 1
            self._tool_totals[key] = total
            self._tool_streaks[key] = streak
            self._last_tool_key = key

            streak_limit: int = self.settings.tool_streak_limit
            total_limit: int = self.settings.tool_total_limit
            if (streak_limit and streak >= streak_limit) or (total_limit and total >= total_limit):
                raise ModelRetry(
                    f"You have called `{func.__name__}` with these exact arguments "
                    f"{total} time(s) this turn ({streak} in a row). Repeating it "
                    "will not change the outcome. Change your approach, use "
                    "different arguments, or finish the task."
                )

            return func(*args, **kwargs)

        return wrapper

    # ===============
    # | Agent tools |
    # ===============
    @mark_as_tool
    def index_algonauts(self, all: bool = False) -> str:
        """Show the Algonauts you can communicate with, displaying their ID and description.

        all (bool): Whether to show all algonauts, regardless of which team you're in.
            Defaults to False.
        """
        logger.info("TOOL: %s requested index %s", self.id, "of all Algonauts" if all else "of team members")
        available: list[Algonaut] = self._registry.get_available(all)
        # Also include own ID so algonauts know which ID they have
        return "\n".join(
            [f"{algonaut.id}: {algonaut.description}" for algonaut in available]
            + [f"{self.id}: {self.description} (this is you)"]
        )

    @mark_as_tool
    def send_mail(self, message: Message) -> str:
        """Send a message to the recipient's inbox."""
        message.sender_id = self.id  # Complete the sender ID of the message
        try:
            recipient: Algonaut = self._registry.get_instance(message.recipient_id)
        except ValueError as e:
            raise ModelRetry("Function call failed. The provided ID could not be found in the registry.") from e

        recipient.inbox.add_message(message)
        self.inbox.add_message(message)

        logger.info("TOOL: %s sent a message to %s", self.id, message.recipient_id)
        return "Message sent."

    @mark_as_tool
    def load_thread(self, thread_id: int) -> str:
        """Load the full thread with a certain ID into context.

        The full conversation transcript is returned as this tool's result.

        Use the `check_inbox` tool to see your threads and their IDs before calling this tool.
        """
        logger.info("TOOL: %s requested the loading of thread %s", self.id, thread_id)
        try:
            thread: Thread = self.inbox.get_thread(thread_id)
        except ThreadNotFoundError as e:
            raise ModelRetry("Function call failed. The thread you requested could not be found.") from e

        if not thread.is_participant(self):
            # Algonaut is not part of this conversation -> re-prompt LLM
            raise ModelRetry(
                "Function call failed. You don't have permission to view this thread."
            ) from ThreadNotAllowedError(f"{self.id} doesn't have permission to view thread {thread.id}")

        # Return transcript as tool result so it uses pydantic's own message loop
        # Mutating `self.current_context` would be invisible for the current run and thus
        #   not be included in `all_messages` after an agent run
        transcript: str = "\n\n".join(msg.to_transcript(self) for msg in thread)
        logger.debug("TOOL: Thread with id %s loaded", thread_id)
        return (
            f"=== Loaded thread {thread_id} ({len(thread)} message(s)) ===\n\n"
            f"{transcript}\n\n"
            f"=== End of thread {thread_id} ==="
        )

    @mark_as_tool
    def unload_thread(self, thread_id: int) -> str:
        """Remove a previously loaded thread transcript from context."""
        logger.info("TOOL: %s requested the unloading of thread %s", self.id, thread_id)

        # Replace result of `load_thread` tool so the call/result pairing remains intact
        found: int = 0
        for message in self.current_context:
            if not isinstance(message, ModelRequest):
                continue
            for part in message.parts:
                if (  # Find the point where `load_thread` was called
                    isinstance(part, ToolReturnPart)
                    and part.tool_name == "load_thread"
                    and isinstance(part.content, str)
                    and f"=== Loaded thread {thread_id} " in part.content
                ):  # Replace the tool call result with a shortened placeholder
                    part.content = f"Thread {thread_id} was loaded earlier and has since been unloaded from context."
                    found += 1

        # Return the result of the tool call itself
        if not found:
            return f"No loaded transcript for thread {thread_id} was found in your context."
        return f"Transcript of thread {thread_id} unloaded ({found} occurrence(s))."

    @mark_as_tool
    def check_inbox(self, truncate_limit: int = 150) -> str:
        """Check your inbox.

        Show the subject and beginning of the most recent message in each thread.

        `truncate_limit` sets how many characters will be shown in the message preview (300 by default).

        Use the `load_thread` tool to load the full conversation into your context.
        """
        logger.info("TOOL: %s requested inbox contents", self.id)
        output: str = ""
        for _, thread in self.inbox:
            preview_msg: Message = thread[-1]
            chars: int = min(truncate_limit, len(preview_msg.content))
            output += f"""
            --- Thread ID: {thread.id} ---
            Participants: {preview_msg.sender_id} <-> {preview_msg.recipient_id}
            Subject: {preview_msg.subject}
            Timestamp: {preview_msg.timestamp}

            {preview_msg.sender_id}: {preview_msg.content[: chars - 1]}
            """

        return output

    @mark_as_tool
    def delegate_task(self, assignee_id: str, description: str) -> str:
        """Create a subtask and assign it to another Algonaut. They will receive a mail with your task description."""
        if self.orchestrator is None or self.current_task_id is None:
            return "Cannot delegate outside of an active run."

        # The loop protection segment was written by an AI.
        # Loop protection -> reject delegations that duplicate an existing task (same
        # assignee and description), otherwise the model can burn the orchestrator's
        # event budget with delegate -> complete -> re-delegate ping-pong.
        for existing in self.orchestrator.tasks.values():
            if existing.assignee_id == assignee_id and existing.description == description:
                if existing.status == TaskStatus.DONE and existing.result:
                    raise ModelRetry(
                        f"This exact task was already delegated to {assignee_id} and is complete "
                        f"(task #{existing.id}). Its result was: {existing.result[:500]!r} "
                        "Use that result, or delegate a more specific follow-up task."
                    )
                raise ModelRetry(
                    f"This exact task is already assigned to {assignee_id} "
                    f"(task #{existing.id}, status: {existing.status.value}). "
                    "Wait for its outcome or check your inbox instead of re-delegating."
                )

        try:
            child = self.orchestrator.create_task(
                parent_id=self.current_task_id,
                assignee_id=assignee_id,
                description=description,
            )
        except ValueError as e:
            raise ModelRetry("You cannot delegate this task any further, you must complete it.") from e

        # Reuse your existing inbox/thread machinery for the child's context.
        message = Message(
            recipient_id=assignee_id,
            subject=f"Task #{child.id}",
            content=description,
        )
        self.send_mail(message)
        child.thread_id = message.thread_id

        logger.info("TOOL: %s delegated task #%s to %s", self.id, child.id, assignee_id)
        return f"Delegated task #{child.id} to {assignee_id}."

    def complete_task(self, summary: str) -> str:
        """Mark the current task as done and report to the parent task.

        Use the summary to briefly describe what was solved in this task,
            what considerations arise and any other information you deem
            useful. Be sure to keep your description short.
        """
        if self.orchestrator is None or self.current_task_id is None:
            # Don't directly prompt a retry since it would be useless
            return "Cannot complete a task outside of an active run."

        task = self.orchestrator.tasks[self.current_task_id]
        task.status = TaskStatus.DONE
        task.result = summary

        if task.parent_id is not None:
            # Notify the agent who assigned the task
            parent = self.orchestrator.tasks[task.parent_id]
            self.send_mail(
                Message(
                    recipient_id=parent.assignee_id,
                    subject=f"Task #{task.id} complete",
                    content=summary,
                )
            )

        return "Task marked as complete. Respond with a succinct summary of what was done. Not more than 5 sentences."

    @mark_as_tool
    def environment_information(self) -> str:
        """Receive information about your environment such as the current date & time"""
        current_datetime: datetime = datetime.now()
        response: str = f"""
        current date & time: {current_datetime.isoformat()}
        weekday: {
            ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][current_datetime.weekday()]
        }
        """
        return response


class AlgonautSettings(BaseModel):
    """The settings to define an Algonaut instance.

    Algonauts are the core unit of the system, using a tiered system of multiple models
    for tool use.
    """

    # Allow arbitrary types so Pydantic doesn't check the stuff inside `ModelSettings`
    model_config: ConfigDict = ConfigDict(arbitrary_types_allowed=True)  # pyright: ignore[reportIncompatibleVariableOverride]

    model_names: list[str] = Field(min_length=1)
    """LLMs to use (from weak to strong), as they are named in LiteLLM"""

    system_prompt: str | os.PathLike[str]
    """Path to system prompt or system prompt itself as a string"""
    jinja_args: dict[str, str] = {}
    """Dictionary for Jinja template variables"""

    # Pass any required settings on to the `Agent` instance
    llm_settings: ModelSettings = ModelSettings()

    # The loop protection attributes were added by an AI.
    # Loop protection (see `Algonaut._guard_tool`)
    tool_streak_limit: int = 3
    """Maximum number of identical *consecutive* tool calls before a `ModelRetry` is
        raised. Catches the pathological back-to-back repetition of a single tool call.
        Set to 0 to disable."""

    tool_total_limit: int = 6
    """Maximum number of identical tool calls per run (regardless of spacing) before a
        `ModelRetry` is raised. Catches alternating ping-pong patterns such as
        `load_thread` -> `check_inbox` -> `load_thread`. Set to 0 to disable."""

    tool_call_budget: int = 30
    """Maximum number of total tool calls per run regardless of their arguments.
        Catches runaway loops that never repeat an identical call (e.g. mailing every
        agent in the registry one after the other). Set to 0 to disable."""


# =================
# | Communication |
# =================
class Registry:
    """A simple registry of all algonauts."""

    # All instances share the same internal registry
    registry: list[Algonaut] = []

    @classmethod
    def algonaut_by_id(cls, id: str) -> Algonaut:
        """Return the Algonaut instance based in its ID, regardless of whether the
        querier has access to that agent or not."""
        instance: Algonaut | None = next((a for a in Registry.registry if a.id == id), None)
        if not instance:
            raise UnregisteredError(f"Algonaut {id} is not in the registry")
        return instance

    def __init__(self, caller: Algonaut) -> None:
        self.querier: Algonaut = caller
        self.registry.append(self.querier)
        logger.debug("Added Algonaut %s to registry", self.querier.id)

    def get_instance(self, id: str) -> Algonaut:
        """Return the Algonaut instance associated with an ID."""
        available: list[Algonaut] = self.get_available(all=True)
        algonaut = next((a for a in available if a.id == id), None)
        if algonaut:
            logger.debug("Registry lookup for ID %s succeeded", id)
            return algonaut

        logger.error("Registry lookup failed: ID %s not found in registry", id)
        raise ValueError("The provided ID could not be found in the registry.")

    def get_available(self, all: bool = False) -> list[Algonaut]:
        """Show all recipients that can be reached from the querying agent.

        all (bool): whether to show all registered algonauts, regardless of which team
            the querier is in. Defaults to False.
        """
        available: list[Algonaut] = [
            a
            for a in self.registry  # Check all agents in registry
            if not a.id == self.querier.id  # Don't contact self
            #           (         same team        ) or (            both agents are team leads          )
            and (all or (a.team == self.querier.team or (self.querier.role == "lead" and a.role == "lead")))
        ]

        return available


class Inbox:
    all_threads: dict[int, Thread] = {}  # Shared thread list, searchable by ID

    def __init__(self, caller: Algonaut) -> None:
        self.querier: Algonaut = caller

    def get_thread(self, thread_id: int) -> Thread:
        """Look up the thread based on its ID in the registry.

        Raises a `ThreadNotFoundError` if the thread ID is not valid.
        """
        thread: Thread | None = Inbox.all_threads.get(thread_id, None)
        if thread:
            logger.debug("Thread lookup succeded for thread ID %s", thread_id)
            return thread

        logger.error("Thread lookup failed for thread ID %s in %s's inbox", thread_id, self.querier.id)
        raise ThreadNotFoundError(f'Thread with ID "{thread_id}" not found')

    def add_message(self, message: Message) -> None:
        """Add a message to the correct thread in the inbox. If no thread ID is specified in the message,
        create a new thread."""
        if message.thread_id is None:
            # No thread specified -> open a new one
            new_thread: Thread = Thread([message])
            Inbox.all_threads[new_thread.id] = new_thread
            logger.info("Created new Thread with ID %s", new_thread.id)
            return

        thread = self.get_thread(message.thread_id)

        # Idempotency -> identity check so messages don't get duplicated
        if not any(existing is message for existing in thread):
            thread.append(message)
            logger.debug("Appended message to thread %s", message.thread_id)

    def __iter__(self) -> Iterator[tuple[int, Thread]]:
        return (
            (thread_id, thread)
            for thread_id, thread in Inbox.all_threads.items()
            if thread.is_participant(self.querier)
        )

    def __getitem__(self, i: int) -> Thread:
        return Inbox.all_threads[i]

    def __len__(self) -> int:
        # Only count the threads that the querier actually has access to
        return sum(1 for _ in self)

    def __contains__(self, thread: Thread) -> bool:
        return thread in Inbox.all_threads


class Thread:
    next_thread_id: int = 0  # Make IDs increment across all `Thread` instances

    def __init__(self, messages: list[Message]) -> None:
        if not messages:
            raise ValueError("A new thread must have at least one message")

        self.messages: list[Message] = messages

        # Check that all messages provided have the same thread ID
        contained_ids: set[int] = {m.thread_id for m in messages if m.thread_id is not None}
        if len(contained_ids) > 1:
            raise ValueError("All messages in a thread must have the same thread_id")

        # Set Thread ID or inherit from the first message in the thread
        thread_id: int | None = messages[0].thread_id
        if thread_id is None:
            thread_id = Thread.next_thread_id
            Thread.next_thread_id += 1
        self.id: int = thread_id

        # Set the thread ID for all messages
        for msg in self.messages:
            msg.thread_id = self.id

    def __iter__(self) -> Iterator[Message]:
        return iter(self.messages)

    def __getitem__(self, i: int) -> Message:
        return self.messages[i]

    def __len__(self) -> int:
        return len(self.messages)

    def __contains__(self, msg: Message) -> bool:
        return msg in self.messages

    def append(self, message: Message) -> None:
        if message.thread_id not in (None, self.id):
            raise ValueError(f"Message already belongs to thread {message.thread_id}, not {self.id}")
        message.thread_id = self.id
        self.messages.append(message)

    def is_participant(self, algonaut: Algonaut) -> bool:
        """Determines whether an algonaut is a participant of this thread."""
        return any(algonaut.id in (msg.sender_id, msg.recipient_id) for msg in self)


class Message(BaseModel):
    """A simple message.

    The message is attached to the correct thread based on its title.
    To create a new thread, make a message with a new title. If the title already
    exists, the message will be appended to the corresponding thread.
    """

    # Filled in by agent
    recipient_id: str = Field(description="The ID of the message receiver. Format is role@team")
    thread_id: int | None = Field(
        description="The ID of the thread when appending to a preexisting thread.",
        default=None,
    )
    subject: str = Field(description="The subject of the message.")
    content: str = Field(description="The content of the message.")

    # Auto-filled
    sender_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_model_message(self, viewer: Algonaut) -> ModelMessage:
        """Converts custom `Message` class instances to Pydantic AI-compatible `ModelMessage`s.

        `viewer` is used to determine which messages were sent and which were received by the agent.

        No `conversation_id` is set on the returned message: pydantic-ai inherits a
        run's `conversation_id` from the message history, so stamping the thread ID
        here would make every message of a run seeded with this history carry it.
        """
        if self.sender_id == viewer.id:
            # Message was sent by the viewing agent -> own response
            formatted_content = self.content
        else:
            # Message was received by the viewing agent
            formatted_content: str = f"""
            ---
            From: {self.sender_id}
            Date: {self.timestamp.isoformat()}
            Subject: {self.subject}
            ---

            {self.content}
            """

        return ModelResponse(
            parts=[TextPart(content=formatted_content)],
            timestamp=self.timestamp,
        )

    def to_transcript(self, viewer: Algonaut) -> str:
        """Render this message as a plain-text transcript entry for `viewer`.

        `viewer` determines whether the message is shown as sent or as received.
        """
        if self.sender_id == viewer.id:
            # Message was sent by the viewing agent -> own response
            return f"[{self.timestamp.isoformat()}] You:\n{self.content}"

        # Message was received by the viewing agent
        return f'[{self.timestamp.isoformat()}] {self.sender_id} regarding "{self.subject}":\n{self.content}'


# ========================
# | Custom error classes |
# ========================
class UnregisteredError(Exception):
    """Raised when an Algonaut is not assigned to a registry but a registry search is attempted."""

    pass


class ThreadNotFoundError(Exception):
    """Raised when a requested conversation thread cannot be found for the calling Algonaut."""

    pass


class ThreadNotAllowedError(Exception):
    """Exception class used when the querying Algonaut doesn't have the permissions to view a thread."""

    pass


# ===========================================
# | Capability to warn before request limit |
# ===========================================
# Adapted from https://pydantic.dev/docs/ai/core-concepts/agent/#wrapping-up-before-the-request-limit
def requests_left(ctx: RunContext[Any]) -> int | None:
    """Calculate how many requests an agent has left in this turn. Returns `None` if the agent has no request limit."""
    return None if settings.MAX_REQUESTS_PER_RUN is None else settings.MAX_REQUESTS_PER_RUN - ctx.usage.requests


@dataclass
class WrapUpNearRequestLimit(AbstractCapability[Any]):
    """Tells the model to produce its output once few requests are left."""

    warn_at: int = 4

    @override
    async def before_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        left = requests_left(ctx)
        if left is not None and left <= self.warn_at:
            if left > 0:
                logger.info("Algonaut came within %s requests of hitting the limit", left)
            else:
                logger.error("Agent has reached request limit")
            request_context.messages.append(
                ModelRequest(
                    [
                        UserPromptPart(
                            f"You are {left} requests away from reaching your limit. Finish your answer now, using what information you have."
                            + " Your next response MUST call the `complete_task` tool, no matter what state your work is in."
                            if left == 1  # Add information on mandatory tool call only when there is one turn left
                            else ""
                        )
                    ]
                )
            )
        return request_context

    @override
    async def prepare_tools(self, ctx: RunContext[Any], tool_defs: list[ToolDefinition]) -> list[ToolDefinition]:
        if requests_left(ctx) == 1:
            logger.debug("Only one request left, removing tool definitions...")
            for tool in tool_defs:
                if tool.name == "complete_task":  # The agent should still be able to complete the task.
                    return [tool]
        return tool_defs
