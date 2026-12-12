from datetime import datetime, timezone

class TaskRepository:
    def __init__(self):
        self.tasks = {}
        self.next_id = 1

    def create(self, task_data: dict):
        task = {
            "id": self.next_id,
            **task_data,
            "created_at": datetime.now(timezone.utc),
        }

        self.tasks[self.next_id] = task
        self.next_id += 1

        return task

    def get_by_id(self, task_id:int):
        return self.tasks.get(task_id)

    def update(self, task_id:int, update_data: dict):
        task  = self.get_by_id(task_id)

        if task is None:
            return None
        
        task.update(update_data)
        return task