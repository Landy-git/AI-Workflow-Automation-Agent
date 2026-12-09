from typing import Literal

from pydantic import BaseModel, Field


class TaskDraft(BaseModel):
    """Structured task fields extracted from an unstructured request."""

    title: str = Field(description="Action-oriented task title, at most 40 characters")
    priority: Literal["High", "Medium", "Low"] = Field(
        description=(
            "Priority. Use High for urgent wording or a due date within 3 days; "
            "Medium for normal requests; Low for non-urgent improvements"
        )
    )
    due_date: str | None = Field(
        default=None,
        description="Deadline in YYYY-MM-DD format. Use null when absent or unclear",
    )
    assignee: str | None = Field(
        default=None,
        description="Person explicitly assigned to the task. Use null when not mentioned; do not guess",
    )
    summary: str = Field(
        description="One sentence describing what needs to be done and why, at most 80 characters"
    )
