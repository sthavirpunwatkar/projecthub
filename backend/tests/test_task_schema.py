import pytest
from pydantic import ValidationError
from datetime import date,timedelta
from app.schemas.task import TaskCreate


#import pytest
from pydantic import ValidationError

from app.schemas.task import TaskCreate


def test_valid_task():
    task = TaskCreate(
        title="Complete backend API",
        priority=" HIGH ",
        start_date=date.today(),
        due_date=date.today() + timedelta(days=7)
    )

    assert task.title == "Complete backend API"
    assert task.priority == "high"


def test_invalid_task():
    with pytest.raises(ValidationError):
        TaskCreate(
            title="Hi",
            priority="urgent",
            
        )


def test_valid_task_dates():
    task = TaskCreate(
        title="Complete backend API",
        priority="medium",
        start_date=date.today(),
        due_date=date.today() + timedelta(days=7)
    )

    assert task.start_date.isoformat() == date.today().isoformat()
    assert task.due_date.isoformat() == (date.today() + timedelta(days=7)).isoformat()


def test_due_date_before_start_date():
    with pytest.raises(ValidationError):
        TaskCreate(
            title="Complete backend API",
            start_date="2026-12-15",
            due_date="2026-12-10",
        )

    

def test_start_date_defaults_to_today():
    task = TaskCreate(
        title="Build ProjectHub",
        due_date=date.today() + timedelta(days=7),
    )

    assert task.start_date == date.today()