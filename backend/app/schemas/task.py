from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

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


    #perform validation before pydantic performs the normal type validation
    @field_validator("priority", mode = "before")
    @classmethod
    def normalize_priority(cls,value):
        if isinstance(value, str):
            return value.strip().lower()
        return value