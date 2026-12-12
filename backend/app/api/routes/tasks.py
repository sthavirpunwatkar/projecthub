from fastapi import APIRouter, HTTPException, status, Depends
from app.api.dependencies import get_task_service

from app.schemas.task import TaskCreate,TaskUpdate, TaskResponse
from app.services.task_service import TaskService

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


