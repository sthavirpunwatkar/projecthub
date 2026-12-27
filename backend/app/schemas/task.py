from datetime import date, datetime
from typing import Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

TaskStatus = Literal["todo", "in_progress", "in_review", "completed"]


#validate incoming task data
class TaskCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    title: str = Field(
        min_length=3,
        max_length=100,

    )

    description : str | None = Field(
        default=None,
        max_length=1000,
    )


    priority: Literal["low", "medium", "high"] = "medium"

    start_date : date = Field(default_factory=date.today)
    due_date : date

    
    #perform validation before pydantic performs the normal type validation
    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls,value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode = "after")
    def validate_dates(self):
        if self.due_date < self.start_date:
            raise ValueError("Due date cannot be earlier than start date")

        return self

class TaskUpdate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    title: str | None = Field(
        default=None,
        min_length=3,
        max_length=100,
    )

    description : str | None = Field(
        default=None,
        max_length=1000,
    )

    priority: Literal["low", "medium", "high"] | None = None

    start_date : date | None = None
    due_date : date | None = None

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.start_date is not None
            and self.due_date is not None
            and self.due_date < self.start_date
        ):
            raise ValueError(
                "Due date cannot be earlier than start date"
            )

        return self

        
#define what api returns
class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True) 
    id : int
    title: str
    description : str | None=None
    priority: Literal["low", "medium", "high"]
    status: TaskStatus
    start_date : date
    due_date : date
    created_at : datetime
    assigned_to : int | None = None

class AssignedTaskResponse(TaskResponse):
    # This list spans projects, and other task routes need the project ID
    project_id : int

class TaskAssign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Required on purpose: null means unassign, an empty body is an error
    user_id: int | None = Field(gt=0, le=2_147_483_647)

class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus

class TaskReplace(TaskCreate):
    pass