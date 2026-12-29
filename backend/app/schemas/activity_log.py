from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ResourceType = Literal["task", "project_member"]

ActivityAction = Literal[
    "task_created",
    "task_updated",
    "task_deleted",
    "task_assigned",
    "task_status_changed",
    "member_added",
    "member_removed",
    "member_role_changed",
]


class ActivityActor(BaseModel):
    """Public actor details. Deliberately has no email."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class ActivityLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    actor: ActivityActor
    resource_type: ResourceType
    resource_id: int
    action: ActivityAction
    details: dict[str, Any]
    created_at: datetime
