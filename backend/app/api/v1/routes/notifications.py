from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_current_user, get_notification_service
from app.api.v1.routes.comments import ResourceId
from app.core.exceptions import NotificationNotFoundException
from app.models.user import User
from app.schemas.notification import (
    MarkAllReadResponse,
    NotificationResponse,
    UnreadCountResponse,
)
from app.services.notification_service import NotificationService

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    return service.list_notifications(
        current_user.id,
        unread_only=unread_only,
        skip=skip,
        limit=limit,
    )


# Static paths must precede /{notification_id} so FastAPI matches them first
@router.get("/unread-count", response_model=UnreadCountResponse)
def get_unread_count(
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    return {"unread_count": service.count_unread(current_user.id)}


@router.patch("/read-all", response_model=MarkAllReadResponse)
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    return {"updated": service.mark_all_as_read(current_user.id)}


@router.get("/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    notification = service.get_notification(notification_id, current_user.id)
    if notification is None:
        raise NotificationNotFoundException(notification_id)
    return notification


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    notification = service.mark_as_read(notification_id, current_user.id)
    if notification is None:
        raise NotificationNotFoundException(notification_id)
    return notification


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(
    notification_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    if not service.delete_notification(notification_id, current_user.id):
        raise NotificationNotFoundException(notification_id)
