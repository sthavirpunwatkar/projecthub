from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_attachment_service, get_current_user
from app.api.v1.routes.comments import ResourceId
from app.api.v1.routes.tasks import handle_project_error
from app.core.storage import CHUNK_SIZE, FileSizeLimitError
from app.models.user import User
from app.schemas.attachment import AttachmentResponse
from app.services.attachment_service import AttachmentService

router = APIRouter(tags=["Attachments"])


def _content_disposition(filename: str) -> str:
    ext = Path(filename).suffix
    ascii_name = filename.encode("ascii", "ignore").decode("ascii").strip()
    if not Path(ascii_name).stem.strip() or ascii_name == ext:
        ascii_name = f"download{ext}"
    encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"


def _stream_file(stream: BinaryIO):
    try:
        while chunk := stream.read(CHUNK_SIZE):
            yield chunk
    finally:
        stream.close()


@router.post(
    "/tasks/{task_id}/attachments",
    response_model=list[AttachmentResponse],
    status_code=status.HTTP_201_CREATED,
)
def upload_attachments(
    task_id: ResourceId,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    service: AttachmentService = Depends(get_attachment_service),
):
    try:
        return service.upload_attachments(task_id, current_user.id, files)
    except (PermissionError, LookupError) as error:
        handle_project_error(error)
    except FileSizeLimitError as error:
        raise HTTPException(status_code=413, detail=str(error))
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )


@router.get(
    "/tasks/{task_id}/attachments",
    response_model=list[AttachmentResponse],
)
def list_attachments(
    task_id: ResourceId,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    service: AttachmentService = Depends(get_attachment_service),
):
    return service.list_attachments(
        task_id,
        current_user.id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/attachments/{attachment_id}",
    response_model=AttachmentResponse,
)
def get_attachment(
    attachment_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: AttachmentService = Depends(get_attachment_service),
):
    return service.get_attachment(attachment_id, current_user.id)


@router.get("/attachments/{attachment_id}/download")
def download_attachment(
    attachment_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: AttachmentService = Depends(get_attachment_service),
):
    attachment, stream = service.open_attachment_download(
        attachment_id, current_user.id
    )
    try:
        headers = {
            "Content-Disposition": _content_disposition(
                attachment.original_filename
            ),
            "Content-Length": str(attachment.file_size),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        }
        return StreamingResponse(
            _stream_file(stream),
            media_type=attachment.content_type,
            headers=headers,
        )
    except Exception:
        stream.close()
        raise


@router.delete(
    "/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_attachment(
    attachment_id: ResourceId,
    current_user: User = Depends(get_current_user),
    service: AttachmentService = Depends(get_attachment_service),
):
    try:
        service.delete_attachment(attachment_id, current_user.id)
    except PermissionError as error:
        handle_project_error(error)
