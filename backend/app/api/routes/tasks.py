from fastapi import APIRouter, HTTPException, status

from app.schemas.task import TaskCreate,TaskUpdate, TaskResponse
from app.repositories.task_repository import TaskRepository
from app.services.task_service import TaskService

router = APIRouter( 
    prefix = "/tasks",
    tags=['Tasks'],

)

repository = TaskRepository()
service = TaskService(repository)


#Recieves the request -> FastAPI validates using TaskCreate -> pass the validate object to services -> return the result 
@router.post(
    "/",
    response_model = TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(task_data:TaskCreate):
    return service.create_task(task_data)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id:int):

    task = service.get_task(task_id)

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not Found"
        )

    return task



@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(task_id: int, task_data: TaskUpdate):

    task = service.update_task(task_id, task_data)

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    return task


