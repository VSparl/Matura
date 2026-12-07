"""Task records, statuses and queue events used by the orchestrator."""

from enum import Enum

from pydantic import BaseModel


class TaskStatus(Enum):
    """Lifecycle states of a task in the orchestrator queue."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"


class TaskExecutionReason(Enum):
    """Reason a task is being run again."""

    NEW_TASK = "new_task"
    CHILD_DONE = "child_done"
    CHILD_FAILED = "child_failed"


class Task(BaseModel):
    """One unit of delegated work and its deterministic execution state."""

    id: int
    parent_id: int | None  # Assigning task, or None for the root task
    assignee_id: str  # Agent responsible for the task
    description: str
    depth: int  # Number of delegation hops from the root
    status: TaskStatus = TaskStatus.PENDING
    thread_id: int | None = None  # Conversation that supplies this turn's history
    result: str | None = None


class TaskExecutionEvent(BaseModel):
    """Queue entry that schedules one turn for a task."""

    task_id: int
    reason: TaskExecutionReason
