from __future__ import annotations

from pydantic_ai import AgentRunResult, ModelMessage
from pydantic_ai.exceptions import UsageLimitExceeded

from matura.core.algonaut import Algonaut, Registry
from matura.core.setup import logger
from matura.core.tasks import Task, TaskExecutionEvent, TaskExecutionReason, TaskStatus


class Orchestrator:
    def __init__(self, max_depth: int = 3, max_events: int = 50) -> None:
        """Task orchestrator.

        max_depth: maximum delegation depth for tasks.
        max_events: maximum numbers of events allowed in one task loop.
        """
        self.tasks: dict[int, Task] = {}
        self.queue: list[TaskExecutionEvent] = []
        self.max_depth: int = max_depth  # Avoid infinite delegation
        self.max_events: int = max_events
        self._next_task_id: int = 0
        self.root_task_id: int | None = None

    def init(self, assignee_id: str, description: str) -> None:
        """Create the root task."""
        root = self.create_task(None, assignee_id, description)
        self.root_task_id = root.id
        self.queue.append(TaskExecutionEvent(task_id=root.id, reason=TaskExecutionReason.NEW_TASK))

    def run(self) -> Task:
        """Run the orchestration loop to solve tasks"""
        steps: int = 0
        while self.queue and steps < self.max_events:
            event = self.queue.pop(0)
            self._run_agent_turn(event)
            steps += 1

        # root_task_id is set in init
        return self.tasks[self.root_task_id]  # pyright: ignore[reportArgumentType]

    def create_task(
        self,
        parent_id: int | None,
        assignee_id: str,
        description: str,
    ) -> Task:
        # Set task depth and ensure it doesn't cross the threshold
        depth = 0 if parent_id is None else self.tasks[parent_id].depth + 1
        if depth > self.max_depth:
            logger.warning("Attempt to create task from #%s rejected due to depth limit of %s", depth, self.max_depth)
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
            # Root task is already enqueued in `init()`, so don't schedule it twice
            self.queue.append(TaskExecutionEvent(task_id=task.id, reason=TaskExecutionReason.NEW_TASK))

        logger.debug("Task %s created as child of task %s", task.id, task.parent_id)
        return task

    def _task_context(self, agent: Algonaut, task: Task) -> list[ModelMessage]:
        """Create the context needed for the task from the conversation from which it originated."""
        if task.thread_id is None:
            # No history to load
            return []
        thread = agent.inbox.get_thread(task.thread_id)
        model_messages: list[ModelMessage] = [msg.to_model_message(agent) for msg in thread]
        return model_messages

    def _generate_turn_prompt(self, task: Task, reason: TaskExecutionReason) -> str:
        """Generate the prompt with which the turn starts, based on the reason for the task."""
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
                "A subtask you delegated has completed. Use `check_inbox` and "
                "`load_thread` to read the result. Then delegate a follow-up, "
                "request a correction by delegating another subtask, or call "
                "`complete_task` if your overall task is done."
            )
        return "A subtask you delegated failed. Inspect your inbox and decide how to recover."

    def _run_agent_turn(self, event: TaskExecutionEvent) -> None:
        """Run one agent turn in which a concrete task gets digested."""
        task: Task = self.tasks[event.task_id]
        task.status = TaskStatus.IN_PROGRESS
        agent: Algonaut = Registry.algonaut_by_id(task.assignee_id)

        # Attach necessary objects and references for this turn
        agent.orchestrator = self
        agent.current_task_id = task.id

        # Call agent using built prompt and history
        history: list[ModelMessage] = self._task_context(agent, task)
        prompt: str = self._generate_turn_prompt(task, event.reason)
        try:
            result: AgentRunResult | None = agent.run_sync(prompt, message_history=history)
        except UsageLimitExceeded:
            if task.status != TaskStatus.DONE:
                raise
            # Task status could have been set to completed in the very last tool call before the usage limit
            logger.warning("Request limit reached *after* task #%s was completed -> accepting result", task.id)
            result = None
        finally:
            # No task-related tool should calls work outside of a turn
            agent.orchestrator = None
            agent.current_task_id = None

        if result is None and task.status != TaskStatus.DONE:
            task.status = TaskStatus.FAILED
            task.result = "agent returned no response"

        if task.parent_id is not None and task.status in (TaskStatus.DONE, TaskStatus.FAILED):
            if task.status == TaskStatus.DONE:
                reason = TaskExecutionReason.CHILD_DONE
                logger.info("%s has completed a task: %s", task.assignee_id, task.result)
            else:
                reason = TaskExecutionReason.CHILD_FAILED

            # Notify parent using new task that this one has finished
            self.queue.append(TaskExecutionEvent(task_id=task.parent_id, reason=reason))

        if task.parent_id is None and task.status == TaskStatus.DONE:  # pyright: ignore[reportUnnecessaryComparison]
            logger.info("Root task completed.")
