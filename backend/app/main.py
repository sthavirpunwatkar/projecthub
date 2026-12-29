from fastapi import FastAPI,Request
from app.api.v1 import api_router
from fastapi.responses import JSONResponse
from app.core.exceptions import (
    AttachmentNotFoundException,
    CommentNotFoundException,
    NotificationNotFoundException,
    TaskNotFoundException,
)
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from typing import Any

app = FastAPI(
    title = "ProjectHub API" ,
    description="collaborative project management platform",
    version="0.1.0",

)

app.include_router(api_router)

@app.exception_handler(TaskNotFoundException)
async def task_not_found_handler(
    request: Request,
    exc: TaskNotFoundException,
):
    return JSONResponse(
        status_code=404,
        content={
            "success": False,
            "error": {
                "code": "TASK_NOT_FOUND",
                "message": exc.message,
            },
        },
    )


@app.exception_handler(CommentNotFoundException)
async def comment_not_found_handler(
    request: Request,
    exc: CommentNotFoundException,
):
    return JSONResponse(
        status_code=404,
        content={
            "success": False,
            "error": {
                "code": "COMMENT_NOT_FOUND",
                "message": exc.message,
            },
        },
    )


@app.exception_handler(NotificationNotFoundException)
async def notification_not_found_handler(
    request: Request,
    exc: NotificationNotFoundException,
):
    return JSONResponse(
        status_code=404,
        content={
            "success": False,
            "error": {
                "code": "NOTIFICATION_NOT_FOUND",
                "message": exc.message,
            },
        },
    )


@app.exception_handler(AttachmentNotFoundException)
async def attachment_not_found_handler(
    request: Request,
    exc: AttachmentNotFoundException,
):
    return JSONResponse(
        status_code=404,
        content={
            "success": False,
            "error": {
                "code": "ATTACHMENT_NOT_FOUND",
                "message": exc.message,
            },
        },
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    # Never send submitted values (such as passwords) back to the client
    details = [
        {key: value for key, value in error.items() if key != "input"}
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": jsonable_encoder(details),
            },
        },
    )


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "ProjectHub",

    }
