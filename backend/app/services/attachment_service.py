import logging
import re
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from fastapi import UploadFile

from app.core.exceptions import (
    AttachmentNotFoundException,
    TaskNotFoundException,
)
from app.core.storage import FileStorage
from app.models.attachment import TaskAttachment
from app.repositories.attachment_repository import AttachmentRepository
from app.repositories.task_repository import TaskRepository
from app.services.comment_service import MODERATOR_ROLES
from app.services.project_service import ProjectService

logger = logging.getLogger(__name__)
MAX_FILENAME_LENGTH = 255
# Strip ASCII/C1 control chars, Unicode bidi overrides, quotes and semicolons
_UNSAFE_CHARS_RE = re.compile(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069";]')

# Extension paired with allowed MIME types to block casual spoofing
ALLOWED_FILE_TYPES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
    ".csv": {"text/csv", "text/plain"},
    ".json": {"application/json", "text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
    ".doc": {"application/msword"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    },
    ".xls": {"application/vnd.ms-excel"},
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    },
    ".zip": {"application/zip", "application/x-zip-compressed"},
}


def sanitize_filename(raw_name: str | None) -> tuple[str, str]:
    if not raw_name:
        raise ValueError("Filename is required")

    # Strip both POSIX and Windows directory components
    base = raw_name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _UNSAFE_CHARS_RE.sub("", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise ValueError("Invalid filename")

    path = Path(cleaned)
    ext = path.suffix.lower()
    stem = path.stem.strip()
    if not ext or not stem:
        raise ValueError("File must have a valid name and extension")

    if len(cleaned) > MAX_FILENAME_LENGTH:
        max_stem = MAX_FILENAME_LENGTH - len(ext)
        if max_stem <= 0:
            raise ValueError("File extension is too long")
        cleaned = f"{stem[:max_stem]}{ext}"

    return cleaned, ext


def validate_file_type(ext: str, content_type: str | None) -> str:
    allowed_mimes = ALLOWED_FILE_TYPES.get(ext)
    if allowed_mimes is None:
        raise ValueError(f"File extension '{ext}' is not allowed")

    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized not in allowed_mimes:
        raise ValueError(
            f"Content type '{normalized or 'unknown'}' is not allowed for '{ext}' files"
        )

    return normalized


class AttachmentService:

    def __init__(
        self,
        repository: AttachmentRepository,
        task_repository: TaskRepository,
        project_service: ProjectService,
        storage: FileStorage,
        max_file_size: int,
        max_files: int,
    ):
        self.repository = repository
        self.task_repository = task_repository
        self.project_service = project_service
        self.storage = storage
        self.max_file_size = max_file_size
        self.max_files = max_files

    def _check_task_access(
        self,
        task_id: int,
        user_id: int,
        write: bool = False,
    ):
        task = self.task_repository.get_by_id_unchecked(task_id)
        if task is None:
            raise TaskNotFoundException(task_id)

        try:
            # Lock project_members before tasks to match remove_member's lock order
            membership = self.project_service.verify_project_membership(
                task.project_id, user_id, for_share=write
            )
        except LookupError:
            # Hide existence of tasks in other projects
            raise TaskNotFoundException(task_id)

        if write:
            task = self.task_repository.get_by_id_unchecked(
                task_id, for_share=True
            )
            if task is None:
                raise TaskNotFoundException(task_id)
            if membership.role == "viewer":
                raise PermissionError("Viewers cannot modify task attachments")

        return membership, task

    def _get_accessible_attachment(
        self,
        attachment_id: int,
        user_id: int,
        *,
        for_share: bool = False,
    ):
        attachment = self.repository.get_by_id_with_task(attachment_id)
        if attachment is None:
            raise AttachmentNotFoundException(attachment_id)

        try:
            membership = self.project_service.verify_project_membership(
                attachment.task.project_id, user_id, for_share=for_share
            )
        except LookupError:
            # Hide existence of attachments in other projects
            raise AttachmentNotFoundException(attachment_id)

        return membership, attachment

    def _cleanup_files(self, keys: list[str]) -> None:
        for key in keys:
            try:
                self.storage.delete(key)
            except OSError:
                logger.warning("Failed to delete attachment file %s", key, exc_info=True)

    def upload_attachments(
        self,
        task_id: int,
        user_id: int,
        files: list[UploadFile],
    ) -> list[TaskAttachment]:
        _, task = self._check_task_access(task_id, user_id, write=True)

        if not files:
            raise ValueError("At least one file is required")
        if len(files) > self.max_files:
            raise ValueError(
                f"Cannot upload more than {self.max_files} files at once"
            )

        # Validate every file before writing anything to disk
        prepared: list[tuple[UploadFile, str, str, str]] = []
        for upload in files:
            original_name, ext = sanitize_filename(upload.filename)
            mime_type = validate_file_type(ext, upload.content_type)
            stored_name = f"{uuid4().hex}{ext}"
            prepared.append((upload, original_name, stored_name, mime_type))

        saved_keys: list[str] = []
        rows: list[TaskAttachment] = []
        try:
            for upload, original_name, stored_name, mime_type in prepared:
                upload.file.seek(0)
                file_size = self.storage.save(
                    stored_name, upload.file, self.max_file_size
                )
                saved_keys.append(stored_name)
                if file_size == 0:
                    raise ValueError("Uploaded file cannot be empty")
                rows.append(
                    TaskAttachment(
                        task_id=task.id,
                        uploaded_by=user_id,
                        original_filename=original_name,
                        stored_filename=stored_name,
                        file_path=stored_name,
                        content_type=mime_type,
                        file_size=file_size,
                    )
                )

            attachments = self.repository.add_many(rows)
            self.repository.commit()
            return attachments
        except Exception:
            try:
                self.repository.rollback()
            except Exception:
                logger.warning(
                    "Database rollback failed after upload error", exc_info=True
                )
            finally:
                self._cleanup_files(saved_keys)
            raise

    def list_attachments(
        self,
        task_id: int,
        user_id: int,
        *,
        skip: int = 0,
        limit: int = 10,
    ) -> list[TaskAttachment]:
        self._check_task_access(task_id, user_id)
        return self.repository.get_by_task(task_id, skip=skip, limit=limit)

    def get_attachment(
        self,
        attachment_id: int,
        user_id: int,
    ) -> TaskAttachment:
        _, attachment = self._get_accessible_attachment(attachment_id, user_id)
        return attachment

    def open_attachment_download(
        self,
        attachment_id: int,
        user_id: int,
    ) -> tuple[TaskAttachment, BinaryIO]:
        attachment = self.get_attachment(attachment_id, user_id)
        try:
            stream = self.storage.open_read(attachment.file_path)
        except FileNotFoundError:
            raise AttachmentNotFoundException(attachment_id)
        return attachment, stream

    def delete_attachment(
        self,
        attachment_id: int,
        user_id: int,
    ) -> None:
        membership, attachment = self._get_accessible_attachment(
            attachment_id, user_id, for_share=True
        )

        if membership.role == "viewer":
            raise PermissionError("Viewers cannot modify task attachments")
        if (
            attachment.uploaded_by != user_id
            and membership.role not in MODERATOR_ROLES
        ):
            raise PermissionError("You can only delete your own attachments")

        # Delete DB row first: safer than leaving a dangling row on disk failure
        file_path = self.repository.delete_by_id(attachment_id)
        if file_path is None:
            raise AttachmentNotFoundException(attachment_id)
        self._cleanup_files([file_path])
