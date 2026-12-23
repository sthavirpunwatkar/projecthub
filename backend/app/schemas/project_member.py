from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ProjectMemberCreate(BaseModel):
    user_id: int
    role: Literal["admin", "member", "viewer"] = "member"


class ProjectMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    user_id: int
    role: Literal["owner", "admin", "member", "viewer"]
    joined_at: datetime

class ProjectMemberUpdate(BaseModel):
    role: Literal["admin","member","viewer"]