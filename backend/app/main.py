from fastapi import FastAPI, status, HTTPException
from datetime import datetime, timezone
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate

app = FastAPI(
    title = "ProjectHub API" ,
    description="collaborative project management platform",
    version="0.1.0",

)



@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "ProjectHub",

    }


@app.post(
    "/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(task:TaskCreate):
    new_task = {
        "id":1,
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "start_date": task.start_date,
        "due_date": task.due_date,
        "created_at": datetime.now(timezone.utc),
    }

    return new_task



@app.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, task_update: TaskUpdate):

    existing_task = tasks.get(task_id)

    if existing_task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    update_data = task_update.model_dump(exclude_unset=True)

    updated_task = {
        **existing_task,
        **update_data,
    }

    if updated_task["title"] is None:
        raise HTTPException(
            status_code=422,
            detail="Title cannot be null",
        )

    if updated_task["priority"] is None:
        raise HTTPException(
            status_code=422,
            detail="Priority cannot be null",
        )

    start = updated_task["start_date"]
    due = updated_task["due_date"]

    if due < start:
        raise HTTPException(
            status_code=422,
            detail="Due date cannot be earlier than start date",
        )

    tasks[task_id] = updated_task

    return updated_task


tasks = {
    1: {
        "id": 1,
        "title": "Build ProjectHub API",
        "description": "Implement task endpoints",
        "priority": "medium",
        "start_date": "2026-12-10",
        "due_date": "2026-12-20",
        "created_at": datetime.now(timezone.utc),
    }
}