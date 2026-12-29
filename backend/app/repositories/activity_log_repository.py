from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.activity_log import ActivityLog


class ActivityLogRepository:

    def __init__(self, db: Session):
        self.db = db

    def add(self, log: ActivityLog) -> None:
        # No commit: the log must be saved together with the change it records
        self.db.add(log)

    def get_by_project(self, project_id: int, skip: int, limit: int):
        statement = (
            select(ActivityLog)
            .options(joinedload(ActivityLog.actor))
            .where(ActivityLog.project_id == project_id)
            # IDs follow insert order, so this is newest first
            .order_by(ActivityLog.id.desc())
            .offset(skip)
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())
