import os
from pathlib import Path
from typing import BinaryIO, Protocol

CHUNK_SIZE = 65_536


class FileSizeLimitError(Exception):
    def __init__(self, max_size: int):
        self.max_size = max_size
        super().__init__(f"File exceeds maximum allowed size of {max_size} bytes")


class FileStorage(Protocol):
    def save(self, stored_filename: str, stream: BinaryIO, max_size: int) -> int: ...
    def open_read(self, file_path: str) -> BinaryIO: ...
    def delete(self, file_path: str) -> None: ...


class LocalFileStorage:

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        if (
            not key
            or key in {".", ".."}
            or "\x00" in key
            or "/" in key
            or "\\" in key
            or Path(key).name != key
        ):
            raise ValueError("Invalid storage path")

        raw = self.base_dir / key
        if raw.is_symlink():
            raise ValueError("Invalid storage path")

        candidate = raw.resolve()
        # resolve() expands parent symlinks, so is_relative_to blocks escapes too
        if not candidate.is_relative_to(self.base_dir) or candidate == self.base_dir:
            raise ValueError("Invalid storage path")

        return candidate

    def save(self, stored_filename: str, stream: BinaryIO, max_size: int) -> int:
        path = self._safe_path(stored_filename)
        # Open before entering cleanup try so FileExistsError never deletes an existing file
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        total = 0
        try:
            with os.fdopen(fd, "wb") as out:
                while chunk := stream.read(CHUNK_SIZE):
                    total += len(chunk)
                    if total > max_size:
                        raise FileSizeLimitError(max_size)
                    out.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return total

    def open_read(self, file_path: str) -> BinaryIO:
        return self._safe_path(file_path).open("rb")

    def delete(self, file_path: str) -> None:
        self._safe_path(file_path).unlink(missing_ok=True)
