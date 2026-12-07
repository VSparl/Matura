"""Synchronous task orchestration for a multi-agent workflow.

The orchestrator owns the task queue and drives one agent turn at a time. It
keeps deterministic task state outside the language model and only passes the
current task, thread history and a reason-specific prompt into an agent.
"""

from __future__ import annotations

from pydantic_ai import AgentRunResult, ModelMessage
from pydantic_ai.exceptions import UsageLimitExceeded

from matura.analytics.events import AnalyticsTurnContext
from matura.analytics.recorder import AnalyticsRecorder
from matura.core.algonaut import Algonaut, Registry
from matura.core.setup import logger, settings
from matura.core.tasks import Task, TaskExecutionEvent, TaskExecutionReason, TaskStatus


def _context_char_count(messages: list[ModelMessage] | None) -> int:
    """Count text characters in a model message list for analytics."""
    total = 0
    for message in messages or []:
        for part in getattr(message, "parts", []) or []:
            content = getattr(part, "content", None)
            total += len(content) if isinstance(content, str) else 0
    return total


class Orchestrator:
    """Drive a FIFO task queue through one sequential agent turn at a time."""

    def __init__(
        self,
        max_depth: int = 3,
        max_turns: int | None = settings.MAX_ORCHESTRATOR_CYCLES,
        *,
        recorder: AnalyticsRecorder | None = None,
        workflow_name: str = "orchestrator",
        export_analytics: bool = True,
        **kwargs: object,
    ) -> None:
        """Create an empty orchestrator.

        `max_depth` limits delegation depth, `max_turns` limits orchestration
        steps and `recorder` optionally collects observational analytics.
        """
        self.tasks: dict[int, Task] = {}
        self.queue: list[TaskExecutionEvent] = []
        self.max_depth: int = max_depth  # Prevent unbounded delegation chains
        self.max_events: int | None = max_turns
        self._next_task_id: int = 0
        self.root_task_id: int | None = None

        candidate_recorder = kwargs.pop("analytics_recorder", None) or kwargs.pop(
            "analytics", None
        )
        analytics_recorder = recorder or (
            candidate_recorder
            if isinstance(candidate_recorder, AnalyticsRecorder)
            else None
        )
        if "auto_export" in kwargs:
            export_analytics = bool(kwargs.pop("auto_export"))
        self.recorder: AnalyticsRecorder | None = analytics_recorder
        self.analytics_recorder: AnalyticsRecorder | None = analytics_recorder
        self.workflow_name: str = workflow_name
        self.export_analytics: bool = bool(export_analytics)
        self._run_active: bool = False
        self._max_events_reached: bool = False
        self._exported: bool = False

    def init(self, assignee_id: str, description: str) -> None:
        """Create the root task."""
        root = self.create_task(None, assignee_id, description)
        self.root_task_id = root.id
        self.queue.append(TaskExecutionEvent(task_id=root.id, reason=TaskExecutionReason.NEW_TASK))

    def run(self) -> Task:
        """Run the orchestration loop to solve tasks."""
        analytics = self.recorder
        if analytics is None:
            # Adopt a recorder that an agent already shares
            analytics = next(
                (
                    getattr(agent, "analytics_recorder", None)
                    for agent in Registry.registry
                    if getattr(agent, "analytics_recorder", None) is not None
                ),
                None,
            )
            self.recorder = analytics
            self.analytics_recorder = analytics
        steps: int = 0
        run_error: BaseException | None = None
        run_started: bool = False
        try:
            if analytics is not None and analytics.enabled:
                try:
                    if analytics.run_record is None:
                        _ = analytics.start_run(
                            workflow_name=self.workflow_name,
                            config={
                                "max_depth": self.max_depth,
                                "max_events": (
                                    self.max_events
                                    if self.max_events is not None
                                    else -1
                                ),
                                "max_requests_per_run": settings.MAX_REQUESTS_PER_RUN,
                            },
                        )
                    run_started = True
                    # Register agents built before this orchestrator got its recorder
                    for agent in Registry.registry:
                        _ = analytics.register_agent(
                            agent.id, agent.role, agent.team, agent.description
                        )
                        if agent.analytics_recorder is None:
                            agent.analytics_recorder = analytics
                            agent.recorder = analytics
                except Exception:
                    logger.exception("Failed to initialise run analytics")

            self._run_active = True
            # FIFO execution keeps task handoffs deterministic
            while self.queue and (
                self.max_events is None or steps < self.max_events
            ):
                event = self.queue.pop(0)
                self._run_agent_turn(event)
                steps += 1

            self._max_events_reached = bool(
                self.max_events is not None
                and self.queue
                and steps >= self.max_events
            )
            # root_task_id is set in init
            if self.root_task_id is None:
                raise RuntimeError(
                    "orchestrator was run before init() created a root task"
                )
            return self.tasks[self.root_task_id]
        except BaseException as error:
            run_error = error
            if analytics is not None and analytics.enabled:
                try:
                    _ = analytics.record_run_error(error)
                except Exception:
                    logger.exception("Failed to record run error analytics")
            raise
        finally:
            self._run_active = False
            if analytics is not None and analytics.enabled and run_started:
                try:
                    root = (
                        self.tasks.get(self.root_task_id)
                        if self.root_task_id is not None
                        else None
                    )
                    if run_error is not None:
                        stop_reason = "error"
                    elif self._max_events_reached:
                        stop_reason = "max_events"
                    elif self.queue:
                        stop_reason = "stopped"
                    else:
                        stop_reason = "queue_empty"
                    statuses = [task.status.value for task in self.tasks.values()]
                    _ = analytics.finish_run(
                        root_task_status=(
                            root.status.value if root is not None else ""
                        ),
                        root_result_length=(
                            len(root.result or "") if root is not None else 0
                        ),
                        stop_reason=stop_reason,
                        max_events_reached=self._max_events_reached,
                        terminal_tasks=sum(
                            1 for status in statuses if status in {"done", "failed"}
                        ),
                        non_terminal_tasks=sum(
                            1
                            for status in statuses
                            if status in {"pending", "in_progress"}
                        ),
                    )
                    if (
                        self.export_analytics
                        and analytics.auto_export
                        and not self._exported
                    ):
                        _ = analytics.export()
                        self._exported = True
                except Exception:
                    logger.exception("Failed to finalise/export run analytics")

    def create_task(
        self,
        parent_id: int | None,
        assignee_id: str,
        description: str,
    ) -> Task:
        """Create a task and enqueue its first turn when it has a parent."""
        # Reject delegation before it exceeds the configured depth
        depth = 0 if parent_id is None else self.tasks[parent_id].depth + 1
        if depth >= self.max_depth:
            logger.warning(
                "Attempt to create task from #%s rejected due to depth limit of %s",
                depth,
                self.max_depth,
            )
            analytics = self.recorder
            if analytics is not None and analytics.enabled:
                try:
                    _ = analytics.record_guardrail(
                        "MAX_DELEGATION_DEPTH",
                        message="maximum delegation depth reached",
                        action_taken="reject",
                        limit_name="max_depth",
                        threshold=self.max_depth,
                        observed=depth,
                        existing_task_id=parent_id,
                    )
                except Exception:
                    logger.exception("Failed to record max-depth analytics")
            raise ValueError("maximum delegation depth reached")

        task = Task(
            id=self._next_task_id,
            parent_id=parent_id,
            assignee_id=assignee_id,
            description=description,
            depth=depth,
        )
        self._next_task_id += 1
        self.tasks[task.id] = task

        if task.parent_id is not None:
            # The root task is enqueued separately by `init`
            self.queue.append(TaskExecutionEvent(task_id=task.id, reason=TaskExecutionReason.NEW_TASK))

        analytics = self.recorder
        if analytics is not None and analytics.enabled:
            try:
                analytics.record_task_created(task)
            except Exception:
                logger.exception("Failed to record task-created analytics")

        logger.debug("Task %s created as child of task %s", task.id, task.parent_id)
        return task

    def task_context(self, agent: Algonaut, task: Task) -> list[ModelMessage]:
        """Convert the task's originating thread into model message history."""
        if task.thread_id is None:
            return []
        thread = agent.inbox.get_thread(task.thread_id)
        model_messages: list[ModelMessage] = [msg.to_model_message(agent) for msg in thread]
        return model_messages

    def _generate_turn_prompt(self, task: Task, reason: TaskExecutionReason) -> str:
        """Build the prompt that explains why this task is running now."""
        if reason == TaskExecutionReason.NEW_TASK:
            return (
                f"You have been assigned task #{task.id}.\n\n"
                f"{task.description}\n\n"
                "Either complete it yourself with `complete_task`, or break it down "
                "and assign subtasks with `delegate_task`. Use `index_algonauts` "
                "to see who is available."
            )
        if reason == TaskExecutionReason.CHILD_DONE:
            return (
                f"A subtask you delegated has completed (Task #{task.id}). Use `check_inbox` and "
                "`load_thread` to read the result. Then delegate a follow-up, "
                "request a correction by delegating another subtask, or call "
                "`complete_task` if your overall task is done."
            )
        return "A subtask you delegated failed. Inspect your inbox and decide how to recover."

    def _turn_has_tool(self, turn_id: int | None, tool_name: str) -> bool:
        """Return whether a tool was called during one analytics turn."""
        analytics = self.recorder
        if analytics is None or turn_id is None:
            return False
        for event in analytics.events:
            if event.turn_id != turn_id:
                continue
            if event.payload.get("tool_name") == tool_name:
                return True
        return False

    def _run_agent_turn(self, event: TaskExecutionEvent) -> None:
        """Execute one task event and apply the resulting task state."""
        task: Task = self.tasks[event.task_id]
        task_status_before = task.status.value
        task.status = TaskStatus.IN_PROGRESS
        agent: Algonaut = Registry.algonaut_by_id(task.assignee_id)

        analytics = self.recorder
        if analytics is not None and agent.analytics_recorder is None:
            agent.analytics_recorder = analytics
            agent.recorder = analytics

        # Task tools need a live orchestrator and task ID during this turn
        agent.orchestrator = self
        agent.current_task_id = task.id

        # Seed the turn with the thread that produced the task
        history: list[ModelMessage] = self.task_context(agent, task)
        prompt: str = self._generate_turn_prompt(task, event.reason)
        turn_id: int | None = None
        result: AgentRunResult[object] | None = None
        request_limit_hit: bool = False
        outcome: str = "incomplete"
        if analytics is not None and analytics.enabled:
            try:
                turn_id = analytics.start_turn(
                    agent_id=agent.id,
                    role=agent.role,
                    team=agent.team,
                    task_id=task.id,
                    reason=event.reason.value,
                    model_index_start=agent.model_index,
                    model_name=agent.current_model_string,
                    context_messages_start=len(history),
                    context_char_count_start=_context_char_count(history),
                    task_status_before=task_status_before,
                )
                agent.analytics_turn_id = turn_id
                agent.analytics_turn = AnalyticsTurnContext(
                    turn_id=turn_id,
                    task_id=task.id,
                    agent_id=agent.id,
                    role=agent.role,
                    team=agent.team,
                    reason=event.reason.value,
                )
                analytics.set_active_turn(turn_id)
            except Exception:
                logger.exception("Failed to start turn analytics")

        try:
            try:
                result = agent.run_sync(prompt, message_history=history)
            except UsageLimitExceeded as error:
                request_limit_hit = True
                outcome = "request_limit_exceeded"
                if analytics is not None and analytics.enabled:
                    try:
                        _ = analytics.record_guardrail(
                            "REQUEST_LIMIT_EXCEEDED",
                            message=str(error),
                            severity="error",
                            action_taken="abort",
                            task_already_done=task.status == TaskStatus.DONE,
                        )
                        setattr(error, "_analytics_guardrail_recorded", True)
                    except Exception:
                        logger.exception("Failed to record request-limit analytics")
                if task.status != TaskStatus.DONE:
                    raise
                # Accept a limit hit if the task completed in the final tool call
                logger.warning(
                    "Request limit reached *after* task #%s was completed -> accepting result",
                    task.id,
                )
                result = None
            except BaseException as error:
                outcome = "error"
                if not bool(getattr(error, "_analytics_guardrail_recorded", False)):
                    if analytics is not None and analytics.enabled:
                        try:
                            _ = analytics.record_guardrail(
                                "AGENT_RUN_ERROR",
                                message=str(error),
                                severity="error",
                                action_taken="abort",
                                error_type=type(error).__name__,
                            )
                            setattr(error, "_analytics_guardrail_recorded", True)
                        except Exception:
                            logger.exception("Failed to record agent-error analytics")
                raise

            # A model response without `complete_task` does not finish a task
            if result is None and task.status != TaskStatus.DONE:
                task.status = TaskStatus.FAILED
                task.result = "agent returned no response"

            if task.parent_id is not None and task.status in (
                TaskStatus.DONE,
                TaskStatus.FAILED,
            ):
                if task.status == TaskStatus.DONE:
                    reason = TaskExecutionReason.CHILD_DONE
                    logger.info(
                        "%s has completed a task: %s", task.assignee_id, task.result
                    )
                else:
                    reason = TaskExecutionReason.CHILD_FAILED

                if analytics is not None and analytics.enabled:
                    try:
                        analytics.record_task_finished(task, parent_notified=True)
                    except Exception:
                        logger.exception("Failed to record task-finished analytics")
                # Queue a parent turn so it can read and act on the child result
                self.queue.append(
                    TaskExecutionEvent(task_id=task.parent_id, reason=reason)
                )
            elif task.parent_id is None and task.status == TaskStatus.DONE:
                if analytics is not None and analytics.enabled:
                    try:
                        analytics.record_task_finished(task, parent_notified=False)
                    except Exception:
                        logger.exception("Failed to record task-finished analytics")
                logger.info("Root task completed.")
            elif task.status == TaskStatus.FAILED and task.parent_id is None:
                if analytics is not None and analytics.enabled:
                    try:
                        analytics.record_task_finished(task, parent_notified=False)
                    except Exception:
                        logger.exception("Failed to record task-finished analytics")

            if task.status == TaskStatus.DONE:
                outcome = "done"
            elif task.status == TaskStatus.FAILED:
                outcome = "failed"
            elif request_limit_hit:
                outcome = "request_limit_exceeded"
            else:
                outcome = "incomplete"
        finally:
            # Task-related tools must not work after the turn ends
            agent.orchestrator = None
            agent.current_task_id = None
            if analytics is not None and analytics.enabled:
                try:
                    complete_called = self._turn_has_tool(turn_id, "complete_task")
                    analytics.finish_turn(
                        turn_id,
                        outcome=outcome,
                        task_status_after=task.status.value,
                        model_index_end=agent.model_index,
                        context_messages_end=len(agent.current_context),
                        context_char_count_end=_context_char_count(
                            agent.current_context
                        ),
                        request_limit_hit=request_limit_hit,
                        model_escalated=any(
                            event.payload.get("guardrail_type") == "MODEL_ESCALATION"
                            for event in analytics.events
                            if event.turn_id == turn_id
                        ),
                        plain_text_output=bool(
                            result is not None
                            and isinstance(getattr(result, "output", None), str)
                            and not complete_called
                        ),
                        complete_task_called=complete_called,
                    )
                except Exception:
                    logger.exception("Failed to finish turn analytics")
                finally:
                    agent.analytics_turn_id = None
                    agent.analytics_turn = None
                    if analytics.active_turn_id == turn_id:
                        analytics.set_active_turn(None)
