class TaskNotFoundException(Exception):
    def __init__(self, task_id: int):
        self.task_id = task_id
        self.message = f"Task with ID {task_id} not found"
        super().__init__(self.message)


class CommentNotFoundException(Exception):
    def __init__(self, comment_id: int):
        self.comment_id = comment_id
        self.message = f"Comment with ID {comment_id} not found"
        super().__init__(self.message)


class NotificationNotFoundException(Exception):
    def __init__(self, notification_id: int):
        self.notification_id = notification_id
        self.message = f"Notification with ID {notification_id} not found"
        super().__init__(self.message)


class AttachmentNotFoundException(Exception):
    def __init__(self, attachment_id: int):
        self.attachment_id = attachment_id
        self.message = f"Attachment with ID {attachment_id} not found"
        super().__init__(self.message)


class InvalidStatusTransition(Exception):
    def __init__(self, current: str, new: str):
        super().__init__(f"Cannot move a task from '{current}' to '{new}'")
