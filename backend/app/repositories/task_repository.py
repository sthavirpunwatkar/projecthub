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

    def get_all(
    self,
    skip: int = 0,
    limit: int = 10,
    priority: str | None = None,
    sort_by: str ="created_at",
    order: str="desc"
    ):
        tasks = list(self.tasks.values())
        if priority:
            tasks = [
                task for task in tasks
                if task["priority"] == priority
            ]

        reverse = order =="desc"

        tasks.sort(
            key= lambda task: task[sort_by],
            reverse=reverse
        )

        return tasks[skip : skip + limit]

    #put method
    def replace(self,task_id: int, task_data: dict):
        if task_id not in self.tasks:
            return None

        task = {
            "id": task_id,
            **task_data,
            "created_at": self.tasks[task_id]["created_at"],
        }

        self.tasks[task_id] = task

        return task

    def delete(self, task_id: int):
        if task_id not in self.tasks:
            return False

        del self.tasks[task_id]
        return True