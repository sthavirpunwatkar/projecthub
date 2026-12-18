from fastapi import APIRouter, HTTPException, status, Depends, Query
from app.api.dependencies import get_task_service

from app.schemas.task import TaskCreate,TaskUpdate, TaskResponse, TaskReplace
from app.services.task_service import TaskService

from typing import List,Literal

router = APIRouter( 
    prefix = "/tasks",
    tags=['Tasks'],

)

#Recieves the request -> FastAPI validates using TaskCreate -> pass the validate object to services -> return the result 
@router.post(
    "/",
    response_model = TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    task_data:TaskCreate,
      service: TaskService = Depends(get_task_service)):
    return service.create_task(task_data)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id:int,
    service: TaskService = Depends(get_task_service)
    ):

    task = service.get_task(task_id)

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not Found"
        )

    return task



@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: int,
    task_data: TaskUpdate,
    service: TaskService = Depends(get_task_service)
    ):

    task = service.update_task(task_id, task_data)

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    return task

@router.get("/", response_model=List[TaskResponse])
def get_all_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    priority: Literal["low", "medium", "high"] | None = None,
    sort_by: Literal["created_at", "due_date", "priority", "title"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    service: TaskService = Depends(get_task_service),
):
    return service.get_all_tasks(
        skip=skip,
        limit=limit,
        priority=priority,
        sort_by=sort_by,
        order=order,
    )

@router.put("/{task_id}", response_model=TaskResponse)
def replace_task(
    task_id: int,
    task_data: TaskReplace,
    service: TaskService = Depends(get_task_service),
):
    task = service.replace_task(task_id, task_data)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    return task

@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    service: TaskService = Depends(get_task_service),
):
    deleted = service.delete_task(task_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )
