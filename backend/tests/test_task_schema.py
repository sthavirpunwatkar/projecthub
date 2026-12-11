import pytest
from pydantic import ValidationError

from app.schemas.task import TaskCreate


#import pytest
from pydantic import ValidationError

from app.schemas.task import TaskCreate


def test_valid_task():
    task = TaskCreate(
        title="Complete backend API",
        priority=" HIGH "
    )

    assert task.title == "Complete backend API"
    assert task.priority == "high"


def test_invalid_task():
    with pytest.raises(ValidationError):
        TaskCreate(
            title="Hi",
            priority="urgent"
        )

    