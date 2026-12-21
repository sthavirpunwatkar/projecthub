
from sqlalchemy import select, or_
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

    def get_by_username_or_email(self, identifier: str):
        statement = select(User).where(
            or_(
                User.username == identifier,
                User.email == identifier.lower(),
            )
        )
        return self.db.scalar(statement)
