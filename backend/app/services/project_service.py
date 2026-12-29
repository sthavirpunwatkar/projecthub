from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreate
from app.services.activity_log_service import ActivityLogService
from app.services.notification_service import NotificationService


class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        activity_log_service: ActivityLogService,
        notification_service: NotificationService,
    ):
        self.repository = repository
        self.activity_log_service = activity_log_service
        self.notification_service = notification_service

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
        membership = self.repository.add_member(
            project_id=project_id,
            user_id=user_id,
            role=role,
        )
        self.activity_log_service.record(
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership.id,
            action="member_added",
            after={"user_id": user_id, "role": role},
        )
        self.notification_service.notify_member_added(
            project_id=project_id,
            project_name=project.name,
            membership_id=membership.id,
            actor_id=actor_id,
            member_user_id=user_id,
            role=role,
        )
        self.repository.commit()

        return membership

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

    def get_project_activities(
        self,
        project_id: int,
        user_id: int,
        skip: int = 0,
        limit: int = 10,
    ):
        self.verify_project_membership(project_id, user_id)

        return self.activity_log_service.list_for_project(
            project_id,
            skip=skip,
            limit=limit,
        )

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
            for_update=True,
        )

        if target_membership is None:
            raise LookupError("Project member not found")

        if target_membership.role == "owner":
            raise ValueError("Owner role cannot be changed")

        old_role = target_membership.role
        if old_role == role:
            return target_membership

        membership = self.repository.update_member_role(
            membership=target_membership,
            role=role,
            # Viewers can't be assignees, so give up their tasks
            unassign_tasks=role == "viewer",
        )
        self.activity_log_service.record(
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership.id,
            action="member_role_changed",
            before={"user_id": user_id, "role": old_role},
            after={"user_id": user_id, "role": role},
        )
        self.notification_service.notify_member_role_changed(
            project_id=project_id,
            project_name=project.name,
            membership_id=membership.id,
            actor_id=actor_id,
            member_user_id=user_id,
            old_role=old_role,
            new_role=role,
        )
        self.repository.commit()

        return membership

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
            for_update=True,
        )

        if target_membership is None:
            raise LookupError("Project member not found")

        if target_membership.role == "owner":
            raise ValueError("Project owner cannot be removed")

        membership_id = target_membership.id
        old_role = target_membership.role

        self.repository.remove_member(target_membership)
        self.activity_log_service.record(
            actor_id=actor_id,
            project_id=project_id,
            resource_type="project_member",
            resource_id=membership_id,
            action="member_removed",
            before={"user_id": user_id, "role": old_role},
        )
        self.notification_service.notify_member_removed(
            project_id=project_id,
            project_name=project.name,
            membership_id=membership_id,
            actor_id=actor_id,
            member_user_id=user_id,
        )
        self.repository.commit()

    def can_be_assigned(self, project_id: int, user_id: int) -> bool:
        membership = self.repository.get_membership(
            project_id,
            user_id,
            for_share=True,
        )

        return (
            membership is not None
            and membership.role != "viewer"
            and membership.user.is_active
        )

    def verify_project_membership(
        self,
        project_id: int,
        user_id: int,
        *,
        for_share: bool = False,
    ):
        project = self.repository.get_by_id(project_id)

        if project is None:
            raise LookupError("Project not found")

        membership = self.repository.get_membership(
            project_id,
            user_id,
            for_share=for_share,
        )

        if membership is None:
            raise LookupError("Project not found")

        return membership