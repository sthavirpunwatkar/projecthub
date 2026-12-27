from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreate


class ProjectService:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    def create_project(self, project_data: ProjectCreate, user_id: int):
        project_dict = project_data.model_dump()

        return self.repository.create(
            project_data=project_dict,
            user_id=user_id,
        )

    def get_project(self, project_id: int, user_id: int):
        return self.repository.get_by_member(
            project_id=project_id,
            user_id=user_id,
        )

    def add_project_member(
    self,
    project_id: int,
    actor_id: int,
    user_id: int,
    role: str,
    ):
        # 1. Check whether the project exists
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        # 2. Check the requesting user's membership
        actor_membership = self.repository.get_membership(
            project_id,
            actor_id,
        )

        if actor_membership is None:
            raise LookupError("Project not found")

        # 3. Only owners and admins can add members
        if actor_membership.role not in ("owner", "admin"):
            raise PermissionError("You cannot manage project members")

        # 4. Admins cannot grant the admin role
        if actor_membership.role == "admin" and role == "admin":
            raise PermissionError("Only the owner can assign admin roles")

        # 5. Check whether the new user exists
        if not self.repository.user_exists(user_id):
            raise LookupError("User not found")

        # 6. Prevent duplicate memberships
        existing_membership = self.repository.get_membership(
            project_id,
            user_id,
        )

        if existing_membership:
            raise ValueError("User is already a project member")

        # 7. Create the membership
        return self.repository.add_member(
            project_id=project_id,
            user_id=user_id,
            role=role,
        )

    def get_project_members(self, project_id: int, user_id: int):
        # Check whether the project exists
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        # Check whether the requesting user belongs to the project
        membership = self.repository.get_membership(
            project_id,
            user_id,
        )

        if membership is None:
            raise LookupError("Project not found")

        return self.repository.get_members(project_id)

    def update_project_member_role(
    self,
    project_id: int,
    actor_id: int,
    user_id: int,
    role: str,
    ):
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        actor_membership = self.repository.get_membership(
            project_id,
            actor_id,
        )

        if actor_membership is None:
            raise LookupError("Project not found")

        if actor_membership.role != "owner":
            raise PermissionError("Only the owner can change member roles")

        target_membership = self.repository.get_membership(
            project_id,
            user_id,
        )

        if target_membership is None:
            raise LookupError("Project member not found")

        if target_membership.role == "owner":
            raise ValueError("Owner role cannot be changed")

        return self.repository.update_member_role(
            membership=target_membership,
            role=role,
            # Viewers can't be assignees, so give up their tasks
            unassign_tasks=role == "viewer",
        )

    def remove_project_member(
    self,
    project_id: int,
    actor_id: int,
    user_id: int,
    ):
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        actor_membership = self.repository.get_membership(
            project_id,
            actor_id,
        )

        if actor_membership is None:
            raise LookupError("Project not found")

        if actor_membership.role != "owner":
            raise PermissionError("Only the owner can remove project members")

        target_membership = self.repository.get_membership(
            project_id,
            user_id,
        )

        if target_membership is None:
            raise LookupError("Project member not found")

        if target_membership.role == "owner":
            raise ValueError("Project owner cannot be removed")

        self.repository.remove_member(target_membership)

    def can_be_assigned(self, project_id: int, user_id: int) -> bool:
        membership = self.repository.get_membership(project_id, user_id)

        return (
            membership is not None
            and membership.role != "viewer"
            and membership.user.is_active
        )

    def verify_project_membership(self, project_id: int, user_id: int):
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        membership = self.repository.get_membership(
            project_id,
            user_id,
        )

        if membership is None:
            raise LookupError("Project not found")

        return membership