from enum import Enum

from pydantic import BaseModel


class TaskStatus(Enum):
    """The different statuses a task can have at any point in time."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"


class TaskExecutionReason(Enum):
    """Reasons for the task execution"""

    NEW_TASK = "new_task"
    CHILD_DONE = "child_done"
    CHILD_FAILED = "child_failed"


class Task(BaseModel):
    """Basic unit of work."""

    id: int
    parent_id: int | None  # Who assigned the task
    assignee_id: str  # Who the task was assigned to
    description: str
    depth: int  # How much this task has been delegated
    status: TaskStatus = TaskStatus.PENDING
    thread_id: int | None = None  # Which conversation thread the task resulted frmo
    result: str | None = None


class TaskExecutionEvent(BaseModel):
    """Specify which task should be executed next and the reason for it."""

    task_id: int
    reason: TaskExecutionReason
