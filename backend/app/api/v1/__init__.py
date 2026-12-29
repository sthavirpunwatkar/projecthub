from fastapi import APIRouter

from app.api.v1.routes import tasks, users
from app.api.v1.routes.projects import router as projects_router
from app.api.v1.routes.comments import router as comments_router
from app.api.v1.routes.notifications import router as notifications_router
from app.api.v1.routes.attachments import router as attachments_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(tasks.router)
api_router.include_router(users.router)
api_router.include_router(projects_router)
api_router.include_router(comments_router)
api_router.include_router(notifications_router)
api_router.include_router(attachments_router)
