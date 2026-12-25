
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(self, user_data: dict):
        user = User(**user_data)

        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)

        return user

    def get_by_id(self, user_id: int):
        statement = select(User).where(User.id == user_id)
        return self.db.scalar(statement)

    def get_by_email(self, email: str):
        statement = select(User).where(User.email == email)
        return self.db.scalar(statement)

    def get_by_username(self, username: str):
        statement = select(User).where(User.username == username)
        return self.db.scalar(statement)

    def username_taken(self, username: str) -> bool:
        # "Alice" and "alice" count as the same username
        statement = select(User.id).where(
            func.lower(User.username) == func.lower(username)
        )
        return self.db.scalars(statement).first() is not None

    def get_by_username_or_email(self, identifier: str):
        # Usernames can't contain "@", so an identifier with one is an email
        if "@" in identifier:
            return self.get_by_email(identifier.lower())

        return self.get_by_username(identifier)
