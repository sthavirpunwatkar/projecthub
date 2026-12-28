from typing import Annotated, List

from fastapi import APIRouter, Depends, Path, Query, status

from app.api.dependencies import get_comment_service, get_current_user
from app.api.v1.routes.tasks import handle_project_error
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentResponse, CommentUpdate
from app.services.comment_service import CommentService

# IDs must fit a PostgreSQL INTEGER; anything else is a 422, not a 500
ResourceId = Annotated[int, Path(gt=0, le=2_147_483_647)]

router = APIRouter(
    prefix="/projects/{project_id}/tasks/{task_id}/comments",
    tags=["Comments"],
)


@router.post(
    "",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    project_id: ResourceId,
    task_id: ResourceId,
    comment_data: CommentCreate,
    current_user: User = Depends(get_current_user),
    service: CommentService = Depends(get_comment_service),
):
    try:
        return service.create_comment(
            project_id=project_id,
            task_id=task_id,
            user_id=current_user.id,
            comment_data=comment_data,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)


@router.get("", response_model=List[CommentResponse])
def get_comments(
    project_id: ResourceId,
    task_id: ResourceId,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: CommentService = Depends(get_comment_service),
):
    try:
        return service.get_comments(
            project_id=project_id,
            task_id=task_id,
            user_id=current_user.id,
            skip=skip,
            limit=limit,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)


@router.patch("/{comment_id}", response_model=CommentResponse)
def update_comment(
    project_id: ResourceId,
    task_id: ResourceId,
    comment_id: ResourceId,
    comment_data: CommentUpdate,
    current_user: User = Depends(get_current_user),
    service: CommentService = Depends(get_comment_service),
):
    try:
        return service.update_comment(
            project_id=project_id,
            task_id=task_id,
            comment_id=comment_id,
            user_id=current_user.id,
            comment_data=comment_data,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    project_id: ResourceId,
    task_id: ResourceId,
    comment_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: CommentService = Depends(get_comment_service),
):
    try:
        service.delete_comment(
            project_id=project_id,
            task_id=task_id,
            comment_id=comment_id,
            user_id=current_user.id,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)
