from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User

class ProjectRepository:
    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        # Member methods only flush; the service decides when to commit
        self.db.commit()

    def create(self, project_data: dict, user_id: int):
        project = Project(
            **project_data,
            created_by=user_id,
        )

        self.db.add(project)
        self.db.flush()

        membership = ProjectMember(
            project_id=project.id,
            user_id=user_id,
            role="owner",
        )

        self.db.add(membership)
        self.db.commit()
        self.db.refresh(project)

        return project

    def get_by_id(self, project_id: int):
        statement = select(Project).where(Project.id == project_id)
        return self.db.scalar(statement)

    def get_by_member(self, project_id: int, user_id: int):
        statement = (
            select(Project)
            .join(ProjectMember)
            .where(
                Project.id == project_id,
                ProjectMember.user_id == user_id,
            )
        )
        return self.db.scalar(statement) 

    def get_membership(
        self,
        project_id: int,
        user_id: int,
        *,
        for_update: bool = False,
        for_share: bool = False,
    ):
        statement = select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )

        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )
        elif for_share:
            statement = (
                statement.with_for_update(read=True, of=ProjectMember)
                .options(joinedload(ProjectMember.user))
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)


    def get_members(self, project_id: int):
        statement = (
            select(ProjectMember)
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.joined_at.asc())
        )
        return list(self.db.scalars(statement).all())


    def user_exists(self, user_id: int) -> bool:
        statement = select(User.id).where(User.id == user_id)
        return self.db.scalar(statement) is not None


    def add_member(
        self,
        project_id: int,
        user_id: int,
        role: str,
    ):
        membership = ProjectMember(
            project_id=project_id,
            user_id=user_id,
            role=role,
        )

        self.db.add(membership)

        try:
            self.db.flush()
        except IntegrityError:
            self.db.rollback()

            # Another request added the same user first
            if self.get_membership(project_id, user_id):
                raise ValueError("User is already a project member")

            raise

        self.db.refresh(membership)

        return membership

    def update_member_role(
    self,
    membership: ProjectMember,
    role: str,
    unassign_tasks: bool = False,
    ):
        membership.role = role
        self.db.flush()

        if unassign_tasks:
            self._unassign_tasks(membership.project_id, membership.user_id)

        self.db.refresh(membership)

        return membership

    def remove_member(self, membership: ProjectMember):
        project_id = membership.project_id
        user_id = membership.user_id
        self.db.delete(membership)
        self.db.flush()
        self._unassign_tasks(project_id, user_id)

    def _unassign_tasks(self, project_id: int, user_id: int):
        # No commit here: the caller saves this with the membership change
        self.db.execute(
            update(Task)
            .where(
                Task.project_id == project_id,
                Task.assigned_to == user_id,
            )
            .values(assigned_to=None)
        )