from fastapi.encoders import jsonable_encoder

from app.models.activity_log import ActivityLog
from app.repositories.activity_log_repository import ActivityLogRepository
from app.schemas.activity_log import ActivityAction, ResourceType


class ActivityLogService:

    def __init__(self, repository: ActivityLogRepository):
        self.repository = repository

    def record(
        self,
        *,
        actor_id: int,
        project_id: int,
        resource_type: ResourceType,
        resource_id: int,
        action: ActivityAction,
        before: dict | None = None,
        after: dict | None = None,
    ) -> None:
        """Add a log to the current transaction. The caller commits."""
        self.repository.add(
            ActivityLog(
                actor_id=actor_id,
                project_id=project_id,
                resource_type=resource_type,
                resource_id=resource_id,
                action=action,
                # Turns dates and similar values into JSON-safe ones
                details=jsonable_encoder({"before": before, "after": after}),
            )
        )

    def list_for_project(
        self,
        project_id: int,
        skip: int = 0,
        limit: int = 10,
    ):
        """The caller must already have checked project membership."""
        return self.repository.get_by_project(project_id, skip, limit)
