import io
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.storage import FileSizeLimitError, LocalFileStorage
from app.models.attachment import TaskAttachment


def test_local_storage_save_read_delete_and_size_limit(tmp_path):
    storage = LocalFileStorage(tmp_path)

    size = storage.save("abc.txt", io.BytesIO(b"hello world"), max_size=100)
    assert size == 11

    with storage.open_read("abc.txt") as fp:
        assert fp.read() == b"hello world"

    with pytest.raises(FileSizeLimitError):
        storage.save("big.txt", io.BytesIO(b"x" * 11), max_size=10)
    assert not (tmp_path / "big.txt").exists()

    storage.delete("abc.txt")
    assert not (tmp_path / "abc.txt").exists()
    # Deleting an already-missing file is harmless
    storage.delete("abc.txt")


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        ".",
        "..",
        "../evil.txt",
        "/etc/passwd",
        "sub/file.txt",
        "a\\b.txt",
        "bad\x00.txt",
    ],
)
def test_local_storage_rejects_path_traversal(tmp_path, bad_key):
    storage = LocalFileStorage(tmp_path)
    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.save(bad_key, io.BytesIO(b"x"), max_size=10)
    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.open_read(bad_key)
    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.delete(bad_key)


def test_local_storage_rejects_symlink_escape(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_bytes(b"secret")

    upload_dir = tmp_path / "uploads"
    storage = LocalFileStorage(upload_dir)
    (upload_dir / "link.txt").symlink_to(secret)

    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.open_read("link.txt")
    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.delete("link.txt")


def test_attachment_db_constraints_and_fks(client, db_session, user_factory):
    owner = user_factory("att_db_owner")
    project_id = client.post(
        "/api/v1/projects/",
        headers=owner["headers"],
        json={"name": "Att Project"},
    ).json()["id"]
    task_id = client.post(
        "/api/v1/tasks/",
        params={"project_id": project_id},
        headers=owner["headers"],
        json={"title": "Att Task", "due_date": "2027-01-31"},
    ).json()["id"]

    # file_size <= 0 rejected
    db_session.add(
        TaskAttachment(
            task_id=task_id,
            uploaded_by=owner["id"],
            original_filename="a.txt",
            stored_filename="uuid1.txt",
            file_path="uuid1.txt",
            content_type="text/plain",
            file_size=0,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Valid row
    row = TaskAttachment(
        task_id=task_id,
        uploaded_by=owner["id"],
        original_filename="a.txt",
        stored_filename="uuid1.txt",
        file_path="uuid1.txt",
        content_type="text/plain",
        file_size=5,
    )
    db_session.add(row)
    db_session.commit()
    assert row.created_at is not None
    assert row.uploader.username == "att_db_owner"

    # Duplicate stored_filename rejected
    db_session.add(
        TaskAttachment(
            task_id=task_id,
            uploaded_by=owner["id"],
            original_filename="b.txt",
            stored_filename="uuid1.txt",
            file_path="uuid1.txt",
            content_type="text/plain",
            file_size=5,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Uploader cannot be deleted (RESTRICT)
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("DELETE FROM users WHERE id = :id"), {"id": owner["id"]}
        )
    db_session.rollback()

    # Deleting task cascades attachment rows
    db_session.execute(
        text("DELETE FROM tasks WHERE id = :id"), {"id": task_id}
    )
    db_session.commit()
    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 0


# --- Filename & MIME validation ---

def test_sanitize_filename_strips_paths_controls_and_caps_length():
    from app.services.attachment_service import sanitize_filename

    assert sanitize_filename("../../etc/passwd.txt") == ("passwd.txt", ".txt")
    assert sanitize_filename(r"C:\evil\dir\report.PDF") == ("report.PDF", ".pdf")
    assert sanitize_filename('bad"\r\n;name.txt') == ("badname.txt", ".txt")

    long_name = f"{'a' * 300}.pdf"
    cleaned, ext = sanitize_filename(long_name)
    assert ext == ".pdf"
    assert len(cleaned) == 255
    assert cleaned.endswith(".pdf")


@pytest.mark.parametrize(
    "bad_name",
    [None, "", "   ", ".", "..", "../../", "noext", ".env", "\x00\x00"],
)
def test_sanitize_filename_rejects_invalid_names(bad_name):
    from app.services.attachment_service import sanitize_filename

    with pytest.raises(ValueError):
        sanitize_filename(bad_name)


def test_validate_file_type_allowlist_and_normalization():
    from app.services.attachment_service import validate_file_type

    assert validate_file_type(".txt", "TEXT/PLAIN; charset=utf-8") == "text/plain"
    assert validate_file_type(".pdf", "application/pdf") == "application/pdf"

    for ext, mime in (
        (".html", "text/html"),
        (".svg", "image/svg+xml"),
        (".exe", "application/octet-stream"),
        (".sh", "text/plain"),
        (".pdf", "image/png"),
        (".png", None),
    ):
        with pytest.raises(ValueError):
            validate_file_type(ext, mime)


# --- API, security, consistency, and concurrency tests ---

@pytest.fixture
def upload_dir(client, tmp_path):
    from app.api.dependencies import get_file_storage
    from app.main import app

    storage_path = tmp_path / "uploads"
    storage = LocalFileStorage(storage_path)
    app.dependency_overrides[get_file_storage] = lambda: storage
    return storage_path


@pytest.fixture
def team(client, user_factory, upload_dir):
    names = ("owner", "admin", "member1", "member2", "viewer", "outsider")
    users = {name: user_factory(f"att_{name}") for name in names}
    owner_h = users["owner"]["headers"]

    project_id = client.post(
        "/api/v1/projects/",
        headers=owner_h,
        json={"name": "Files"},
    ).json()["id"]

    for name, role in (
        ("admin", "admin"),
        ("member1", "member"),
        ("member2", "member"),
        ("viewer", "viewer"),
    ):
        assert (
            client.post(
                f"/api/v1/projects/{project_id}/members",
                headers=owner_h,
                json={"user_id": users[name]["id"], "role": role},
            ).status_code
            == 201
        )

    task_id = client.post(
        "/api/v1/tasks/",
        params={"project_id": project_id},
        headers=owner_h,
        json={"title": "Has files", "due_date": "2027-01-31"},
    ).json()["id"]

    return {**users, "project_id": project_id, "task_id": task_id, "upload_dir": upload_dir}


def _upload(client, task_id, headers, files):
    return client.post(
        f"/api/v1/tasks/{task_id}/attachments",
        headers=headers,
        files=files,
    )


def test_attachments_require_authentication(client, team):
    tid = team["task_id"]
    assert (
        client.post(
            f"/api/v1/tasks/{tid}/attachments",
            files=[("files", ("a.txt", b"hi", "text/plain"))],
        ).status_code
        == 401
    )
    assert client.get(f"/api/v1/tasks/{tid}/attachments").status_code == 401
    assert client.get("/api/v1/attachments/1").status_code == 401
    assert client.get("/api/v1/attachments/1/download").status_code == 401
    assert client.delete("/api/v1/attachments/1").status_code == 401


def test_upload_single_multiple_and_duplicate_names(client, team, db_session):
    tid = team["task_id"]
    headers = team["member1"]["headers"]

    resp = _upload(
        client,
        tid,
        headers,
        [
            ("files", ("notes.txt", b"first", "text/plain")),
            ("files", ("notes.txt", b"second", "text/plain")),
            ("files", ("spec.pdf", b"%PDF-1.4", "application/pdf")),
        ],
    )
    assert resp.status_code == 201
    items = resp.json()
    assert len(items) == 3

    # Public metadata omits storage paths and uploader email
    for item in items:
        assert "stored_filename" not in item
        assert "file_path" not in item
        assert item["uploader"] == {
            "id": team["member1"]["id"],
            "username": "att_member1",
        }
        assert "email" not in item["uploader"]

    stored = list(db_session.scalars(select(TaskAttachment)).all())
    assert len(stored) == 3
    assert len({r.stored_filename for r in stored}) == 3
    assert len(list(team["upload_dir"].iterdir())) == 3


def test_download_returns_bytes_and_safe_headers(client, team):
    tid = team["task_id"]
    payload = b"hello attachment bytes"
    created = _upload(
        client,
        tid,
        team["owner"]["headers"],
        [("files", ("report.txt", payload, "text/plain; charset=utf-8"))],
    ).json()[0]

    dl = client.get(
        f"/api/v1/attachments/{created['id']}/download",
        headers=team["viewer"]["headers"],
    )
    assert dl.status_code == 200
    assert dl.content == payload
    assert dl.headers["content-type"].startswith("text/plain")
    assert dl.headers["content-length"] == str(len(payload))
    assert dl.headers["x-content-type-options"] == "nosniff"
    assert dl.headers["content-disposition"].startswith("attachment;")
    assert "report.txt" in dl.headers["content-disposition"]


def test_list_attachments_pagination_and_ordering(client, team):
    tid = team["task_id"]
    headers = team["owner"]["headers"]
    ids = [
        _upload(
            client,
            tid,
            headers,
            [("files", (f"f{i}.txt", f"body{i}".encode(), "text/plain"))],
        ).json()[0]["id"]
        for i in range(3)
    ]

    page1 = client.get(
        f"/api/v1/tasks/{tid}/attachments",
        params={"skip": 0, "limit": 2},
        headers=headers,
    )
    page2 = client.get(
        f"/api/v1/tasks/{tid}/attachments",
        params={"skip": 2, "limit": 2},
        headers=headers,
    )
    assert page1.status_code == 200
    assert page2.status_code == 200
    assert [a["id"] for a in page1.json()] == [ids[2], ids[1]]
    assert [a["id"] for a in page2.json()] == [ids[0]]

    for bad in ({"skip": -1}, {"limit": 0}, {"limit": 101}):
        assert (
            client.get(
                f"/api/v1/tasks/{tid}/attachments", params=bad, headers=headers
            ).status_code
            == 422
        )


def test_invalid_uploads_rejected_with_no_leftover_files(
    client, team, db_session, monkeypatch
):
    tid = team["task_id"]
    headers = team["member1"]["headers"]

    # Bad extension, spoofed MIME, 0-byte file, too many files
    assert (
        _upload(
            client, tid, headers, [("files", ("x.html", b"<b>", "text/html"))]
        ).status_code
        == 400
    )
    assert (
        _upload(
            client, tid, headers, [("files", ("x.pdf", b"hi", "image/png"))]
        ).status_code
        == 400
    )
    assert (
        _upload(
            client, tid, headers, [("files", ("empty.txt", b"", "text/plain"))]
        ).status_code
        == 400
    )
    assert (
        _upload(
            client,
            tid,
            headers,
            [("files", (f"f{i}.txt", b"a", "text/plain")) for i in range(11)],
        ).status_code
        == 400
    )

    # Multi-file upload where file #2 exceeds size limit removes file #1 too
    monkeypatch.setattr("app.api.dependencies.MAX_UPLOAD_SIZE_BYTES", 10)
    resp = _upload(
        client,
        tid,
        headers,
        [
            ("files", ("ok.txt", b"12345", "text/plain")),
            ("files", ("big.txt", b"12345678901", "text/plain")),
        ],
    )
    assert resp.status_code == 413
    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 0
    assert list(team["upload_dir"].iterdir()) == []


def test_upload_cleans_up_files_on_db_commit_failure(
    client, team, db_session, monkeypatch
):
    from app.repositories.attachment_repository import AttachmentRepository

    def boom(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(AttachmentRepository, "commit", boom)

    with pytest.raises(RuntimeError, match="boom"):
        _upload(
            client,
            team["task_id"],
            team["member1"]["headers"],
            [("files", ("doc.txt", b"payload", "text/plain"))],
        )

    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 0
    assert list(team["upload_dir"].iterdir()) == []


def test_path_traversal_upload_filename_is_sanitized(client, team, db_session):
    resp = _upload(
        client,
        team["task_id"],
        team["member1"]["headers"],
        [("files", ("../../etc/passwd.txt", b"safe", "text/plain"))],
    )
    assert resp.status_code == 201
    assert resp.json()[0]["original_filename"] == "passwd.txt"

    row = db_session.scalar(select(TaskAttachment))
    assert "/" not in row.stored_filename
    assert ".." not in row.stored_filename
    assert (team["upload_dir"] / row.stored_filename).is_file()


def test_rbac_and_cross_project_isolation(client, team):
    tid = team["task_id"]
    att_id = _upload(
        client,
        tid,
        team["member1"]["headers"],
        [("files", ("m1.txt", b"mine", "text/plain"))],
    ).json()[0]["id"]

    # Viewer: read/download OK, upload/delete 403
    assert (
        client.get(
            f"/api/v1/tasks/{tid}/attachments", headers=team["viewer"]["headers"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/attachments/{att_id}", headers=team["viewer"]["headers"]
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/attachments/{att_id}/download",
            headers=team["viewer"]["headers"],
        ).status_code
        == 200
    )
    assert (
        _upload(
            client,
            tid,
            team["viewer"]["headers"],
            [("files", ("v.txt", b"no", "text/plain"))],
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}", headers=team["viewer"]["headers"]
        ).status_code
        == 403
    )

    # Another member cannot delete member1's attachment
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}", headers=team["member2"]["headers"]
        ).status_code
        == 403
    )

    # Outsider gets 404 (matching nonexistent IDs) on all 5 routes
    outsider_h = team["outsider"]["headers"]
    for target_tid in (tid, 999999):
        resp = _upload(
            client,
            target_tid,
            outsider_h,
            [("files", ("o.txt", b"no", "text/plain"))],
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"
        resp = client.get(f"/api/v1/tasks/{target_tid}/attachments", headers=outsider_h)
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"

    for target_aid in (att_id, 999999):
        for resp in (
            client.get(f"/api/v1/attachments/{target_aid}", headers=outsider_h),
            client.get(
                f"/api/v1/attachments/{target_aid}/download", headers=outsider_h
            ),
            client.delete(f"/api/v1/attachments/{target_aid}", headers=outsider_h),
        ):
            assert resp.status_code == 404
            assert resp.json()["error"]["code"] == "ATTACHMENT_NOT_FOUND"

    # Invalid IDs return 422
    for bad_id in (0, "abc", 99999999999):
        assert (
            client.get(
                f"/api/v1/attachments/{bad_id}", headers=team["owner"]["headers"]
            ).status_code
            == 422
        )

    # Admin can moderate-delete member1's attachment; owner can delete member2's
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}", headers=team["admin"]["headers"]
        ).status_code
        == 204
    )
    m2_id = _upload(
        client,
        tid,
        team["member2"]["headers"],
        [("files", ("m2.txt", b"data", "text/plain"))],
    ).json()[0]["id"]
    assert (
        client.delete(
            f"/api/v1/attachments/{m2_id}", headers=team["owner"]["headers"]
        ).status_code
        == 204
    )


def test_missing_disk_file_returns_404(client, team, db_session):
    att_id = _upload(
        client,
        team["task_id"],
        team["owner"]["headers"],
        [("files", ("gone.txt", b"bye", "text/plain"))],
    ).json()[0]["id"]

    row = db_session.scalar(
        select(TaskAttachment).where(TaskAttachment.id == att_id)
    )
    (team["upload_dir"] / row.stored_filename).unlink()

    resp = client.get(
        f"/api/v1/attachments/{att_id}/download",
        headers=team["owner"]["headers"],
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "ATTACHMENT_NOT_FOUND"


def test_delete_removes_row_and_file_and_concurrent_delete_safe(
    client, team, db_session
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.api.dependencies import get_attachment_service
    from app.core.database import SessionLocal
    from app.core.exceptions import AttachmentNotFoundException

    # Single delete removes both DB row and file on disk
    single_id = _upload(
        client,
        team["task_id"],
        team["member1"]["headers"],
        [("files", ("del.txt", b"delete me", "text/plain"))],
    ).json()[0]["id"]
    row = db_session.scalar(
        select(TaskAttachment).where(TaskAttachment.id == single_id)
    )
    stored_path = team["upload_dir"] / row.stored_filename
    assert stored_path.exists()

    assert (
        client.delete(
            f"/api/v1/attachments/{single_id}",
            headers=team["member1"]["headers"],
        ).status_code
        == 204
    )
    assert not stored_path.exists()
    assert (
        client.delete(
            f"/api/v1/attachments/{single_id}",
            headers=team["member1"]["headers"],
        ).status_code
        == 404
    )

    # Concurrent double-delete: one succeeds, one raises AttachmentNotFoundException
    race_id = _upload(
        client,
        team["task_id"],
        team["owner"]["headers"],
        [("files", ("race.txt", b"race", "text/plain"))],
    ).json()[0]["id"]
    db_session.commit()

    storage = LocalFileStorage(team["upload_dir"])
    barrier = Barrier(2)

    def remove():
        session = SessionLocal()
        try:
            service = get_attachment_service(session, storage)
            barrier.wait(timeout=5)
            try:
                service.delete_attachment(race_id, team["owner"]["id"])
                return True
            except AttachmentNotFoundException:
                return False
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [f.result() for f in (pool.submit(remove), pool.submit(remove))]

    assert sorted(results) == [False, True]
    assert list(team["upload_dir"].iterdir()) == []


# --- Independent review regression tests ---

def test_local_storage_save_does_not_delete_existing_file(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.save("keep.txt", io.BytesIO(b"original"), max_size=100)

    with pytest.raises(FileExistsError):
        storage.save("keep.txt", io.BytesIO(b"overwrite"), max_size=100)

    with storage.open_read("keep.txt") as fp:
        assert fp.read() == b"original"


def test_local_storage_rejects_intra_dir_symlink(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.save("real.txt", io.BytesIO(b"secret"), max_size=100)
    (tmp_path / "alias.txt").symlink_to(tmp_path / "real.txt")

    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.open_read("alias.txt")
    with pytest.raises(ValueError, match="Invalid storage path"):
        storage.delete("alias.txt")
    assert (tmp_path / "real.txt").read_bytes() == b"secret"


def test_upload_cleans_up_files_even_if_rollback_fails(
    client, team, monkeypatch
):
    from app.repositories.attachment_repository import AttachmentRepository

    def commit_boom(self):
        raise RuntimeError("commit boom")

    def rollback_boom(self):
        raise RuntimeError("rollback boom")

    monkeypatch.setattr(AttachmentRepository, "commit", commit_boom)
    monkeypatch.setattr(AttachmentRepository, "rollback", rollback_boom)

    with pytest.raises(RuntimeError, match="commit boom"):
        _upload(
            client,
            team["task_id"],
            team["member1"]["headers"],
            [("files", ("doc.txt", b"payload", "text/plain"))],
        )

    assert list(team["upload_dir"].iterdir()) == []


def test_sanitize_filename_strips_bidi_and_c1_and_rejects_long_ext():
    from app.services.attachment_service import sanitize_filename

    assert sanitize_filename("invoice\u202efdp.txt") == ("invoicefdp.txt", ".txt")
    assert sanitize_filename("line\u0085break.txt") == ("linebreak.txt", ".txt")
    with pytest.raises(ValueError, match="extension is too long"):
        sanitize_filename("a." + "x" * 300)


@pytest.mark.parametrize(
    ("original_name", "expected_encoded"),
    [
        ("日本語.pdf", "%E6%97%A5%E6%9C%AC%E8%AA%9E.pdf"),
        ("café.pdf", "caf%C3%A9.pdf"),
    ],
)
def test_download_non_ascii_filename_uses_safe_fallback_and_no_store(
    client, team, original_name, expected_encoded
):
    created = _upload(
        client,
        team["task_id"],
        team["owner"]["headers"],
        [("files", (original_name, b"%PDF-1.4", "application/pdf"))],
    ).json()[0]

    dl = client.get(
        f"/api/v1/attachments/{created['id']}/download",
        headers=team["owner"]["headers"],
    )
    assert dl.status_code == 200
    assert dl.headers["cache-control"] == "private, no-store"
    assert 'filename="download.pdf"' in dl.headers["content-disposition"]
    assert f"filename*=UTF-8''{expected_encoded}" in dl.headers[
        "content-disposition"
    ]


def test_multi_file_upload_empty_and_invalid_second_leave_no_files(
    client, team, db_session
):
    tid = team["task_id"]
    headers = team["member1"]["headers"]

    # Invalid extension on 2nd file: 1st file is never written
    assert (
        _upload(
            client,
            tid,
            headers,
            [
                ("files", ("ok.txt", b"hello", "text/plain")),
                ("files", ("bad.html", b"<b>", "text/html")),
            ],
        ).status_code
        == 400
    )
    # Empty 2nd file: 1st file is cleaned up
    assert (
        _upload(
            client,
            tid,
            headers,
            [
                ("files", ("ok.txt", b"hello", "text/plain")),
                ("files", ("empty.txt", b"", "text/plain")),
            ],
        ).status_code
        == 400
    )
    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 0
    assert list(team["upload_dir"].iterdir()) == []


def test_exact_size_boundary_and_multi_chunk_oversized(
    client, team, db_session, monkeypatch
):
    from app.core.storage import CHUNK_SIZE

    tid = team["task_id"]
    headers = team["member1"]["headers"]
    monkeypatch.setattr("app.api.dependencies.MAX_UPLOAD_SIZE_BYTES", CHUNK_SIZE)

    ok = _upload(
        client,
        tid,
        headers,
        [("files", ("exact.txt", b"a" * CHUNK_SIZE, "text/plain"))],
    )
    assert ok.status_code == 201
    assert ok.json()[0]["file_size"] == CHUNK_SIZE

    too_big = _upload(
        client,
        tid,
        headers,
        [("files", ("over.txt", b"a" * (CHUNK_SIZE + 1), "text/plain"))],
    )
    assert too_big.status_code == 413
    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 1
    assert len(list(team["upload_dir"].iterdir())) == 1


def test_downgraded_viewer_and_missing_disk_delete(client, team, db_session):
    att_id = _upload(
        client,
        team["task_id"],
        team["member1"]["headers"],
        [("files", ("own.txt", b"mine", "text/plain"))],
    ).json()[0]["id"]

    # Downgrade member1 to viewer: can no longer delete own attachment
    assert (
        client.patch(
            f"/api/v1/projects/{team['project_id']}/members/{team['member1']['id']}",
            headers=team["owner"]["headers"],
            json={"role": "viewer"},
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}",
            headers=team["member1"]["headers"],
        ).status_code
        == 403
    )

    # Deleting when file is already missing on disk still succeeds cleanly
    row = db_session.scalar(
        select(TaskAttachment).where(TaskAttachment.id == att_id)
    )
    (team["upload_dir"] / row.stored_filename).unlink()
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}",
            headers=team["owner"]["headers"],
        ).status_code
        == 204
    )
    assert db_session.scalar(select(func.count(TaskAttachment.id))) == 0


def test_outsider_with_own_project_gets_404_for_invalid_upload(client, team):
    # Outsider owns a separate project
    other_project = client.post(
        "/api/v1/projects/",
        headers=team["outsider"]["headers"],
        json={"name": "Other"},
    )
    assert other_project.status_code == 201

    resp = _upload(
        client,
        team["task_id"],
        team["outsider"]["headers"],
        [("files", ("evil.html", b"<b>", "text/html"))],
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TASK_NOT_FOUND"
