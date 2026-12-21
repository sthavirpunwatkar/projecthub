
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate
from app.core.security import hash_password, verify_password


class UserService:

    def __init__(self, repository: UserRepository):
        self.repository = repository

    def register_user(self, user_data: UserCreate):
        email = str(user_data.email).strip().lower()

        existing_email = self.repository.get_by_email(email)

        if existing_email:
            raise ValueError("Email is already registered")

        existing_username = self.repository.get_by_username(
            user_data.username
        )

        if existing_username:
            raise ValueError("Username is already taken")

        hashed_password = hash_password(user_data.password)

        user_dict = {
            "username": user_data.username,
            "email": email,
            "hashed_password": hashed_password,
        }

        return self.repository.create(user_dict)

    def authenticate_user(self, identifier: str, password: str):
        identifier = identifier.strip()

        user = self.repository.get_by_username_or_email(identifier)

        if not user:
            return None

        if not verify_password(password, user.hashed_password):
            return None

        if not user.is_active:
            return None

        return user