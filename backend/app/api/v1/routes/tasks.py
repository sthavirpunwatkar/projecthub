
from fastapi import APIRouter, HTTPException, status, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from app.api.dependencies import get_task_service, get_current_user
from app.core.exceptions import InvalidStatusTransition, TaskNotFoundException
from app.schemas.task import (
    AssignedTaskResponse,
    TaskAssign,
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskReplace,
    TaskStatus,
    TaskStatusUpdate,
)
from app.services.task_service import TaskService
from app.models.user import User
from typing import List, Literal


router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
)


def handle_project_error(error: Exception):
    if isinstance(error, PermissionError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    if isinstance(error, LookupError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )


@router.post(
    "/",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    project_id: int,
    task_data: TaskCreate,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        return service.create_task(
            task_data=task_data,
            user_id=current_user.id,
            project_id=project_id,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)


@router.get("/assigned-to-me", response_model=List[AssignedTaskResponse])
def get_my_assigned_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return service.get_assigned_tasks(current_user.id, skip, limit)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: int,
    project_id: int,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        task = service.get_task(
            task_id,
            project_id=project_id,
            user_id=current_user.id,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)

    if task is None:
        raise TaskNotFoundException(task_id)

    return task


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: int,
    project_id: int,
    task_data: TaskUpdate,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        task = service.update_task(
            task_id,
            project_id,
            current_user.id,
            task_data,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)
    except ValidationError as error:
        # The merged (saved + patched) task is invalid
        raise RequestValidationError(error.errors())

    if task is None:
        raise TaskNotFoundException(task_id)

    return task


@router.get("/", response_model=List[TaskResponse])
def get_all_tasks(
    project_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    priority: Literal["low", "medium", "high"] | None = None,
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    sort_by: Literal["created_at", "due_date", "priority", "title"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    service: TaskService = Depends(get_task_service),
    current_user: User = Depends(get_current_user),
):
    try:
        return service.get_all_tasks(
            project_id=project_id,
            user_id=current_user.id,
            skip=skip,
            limit=limit,
            priority=priority,
            sort_by=sort_by,
            order=order,
            status=task_status,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)


@router.put("/{task_id}", response_model=TaskResponse)
def replace_task(
    task_id: int,
    project_id: int,
    task_data: TaskReplace,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        task = service.replace_task(
            task_id,
            project_id,
            current_user.id,
            task_data,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)

    if task is None:
        raise TaskNotFoundException(task_id)

    return task


@router.patch("/{task_id}/assignee", response_model=TaskResponse)
def assign_task(
    task_id: int,
    project_id: int,
    assignment: TaskAssign,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        task = service.assign_task(
            task_id,
            project_id,
            current_user.id,
            assignment.user_id,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )

    if task is None:
        raise TaskNotFoundException(task_id)

    return task


@router.patch("/{task_id}/status", response_model=TaskResponse)
def change_task_status(
    task_id: int,
    project_id: int,
    change: TaskStatusUpdate,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        task = service.change_status(
            task_id,
            project_id,
            current_user.id,
            change.status,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)
    except InvalidStatusTransition as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )

    if task is None:
        raise TaskNotFoundException(task_id)

    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    project_id: int,
    current_user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    try:
        deleted = service.delete_task(
            task_id,
            project_id,
            current_user.id,
        )
    except (PermissionError, LookupError) as error:
        handle_project_error(error)

    if not deleted:
        raise TaskNotFoundException(task_id)
