from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

NotificationResourceType = Literal["task", "comment", "project_member"]

NotificationType = Literal[
    "task_assigned",
    "task_unassigned",
    "task_status_changed",
    "comment_added",
    "member_added",
    "member_role_changed",
    "member_removed",
]


class NotificationActor(BaseModel):
    """Public actor details. Deliberately has no email."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    resource_type: NotificationResourceType
    resource_id: int
    notification_type: NotificationType
    title: str
    message: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime
    actor: NotificationActor


class UnreadCountResponse(BaseModel):
    unread_count: int


class MarkAllReadResponse(BaseModel):
    updated: int
