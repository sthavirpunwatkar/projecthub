from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User

class ProjectRepository:
    def __init__(self, db: Session):
        self.db = db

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

    def get_membership(self, project_id: int, user_id: int):
        statement = select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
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
            self.db.commit()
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
    ):
        membership.role = role

        self.db.commit()
        self.db.refresh(membership)

        return membership

    def remove_member(self, membership: ProjectMember):
        self.db.delete(membership)
        self.db.commit()