from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AttachmentUploader(BaseModel):
    """Public uploader details. Deliberately has no email."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class AttachmentResponse(BaseModel):
    """Public metadata. Deliberately omits stored_filename and file_path."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    original_filename: str
    content_type: str
    file_size: int
    created_at: datetime
    uploader: AttachmentUploader
