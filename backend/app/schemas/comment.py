from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CommentCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    # Whitespace is stripped before the length check.
    # The pattern rejects NUL, which PostgreSQL cannot store.
    content: str = Field(
        min_length=1,
        max_length=2000,
        pattern=r"^[^\x00]*$",
    )


class CommentUpdate(CommentCreate):
    # Content is the only editable field, so the rules are identical
    pass


class CommentAuthor(BaseModel):
    """Public author details. Deliberately has no email."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    content: str
    author: CommentAuthor
    created_at: datetime
    updated_at: datetime
