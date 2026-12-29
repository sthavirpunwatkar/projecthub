# ProjectHub

A collaborative project management platform: a FastAPI and PostgreSQL
backend, with a React frontend that is still a placeholder.

## Requirements

- Python 3.15 (the version used in development)
- Docker, for PostgreSQL
- Node.js and npm, for the frontend

## Backend setup

From the project root, start the database:

```bash
docker compose up -d
```

Then set up and run the API:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # skip if you already have a .env
```

Set `SECRET_KEY` in `.env`, then:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000
- Interactive docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

## Environment variables

| Name           | Required | Purpose                              |
| -------------- | -------- | ------------------------------------ |
| `SECRET_KEY`            | Yes      | Signs login tokens                                                                      |
| `DATABASE_URL`          | Yes      | SQLAlchemy connection string                                                            |
| `SQL_ECHO`              | No       | `true` logs SQL, with values hidden                                                     |
| `UPLOAD_DIR`            | No       | Attachment storage directory (blank defaults to `backend/uploads`; relative paths resolve against `backend/`) |
| `MAX_UPLOAD_SIZE_BYTES` | No       | Max size per uploaded file in bytes (default `10485760`, must be positive)              |
| `MAX_FILES_PER_UPLOAD`  | No       | Max files per upload request (default `10`, must be positive)                           |

## Tests

From `backend`, with `.env` in place and the database running
(`docker compose up -d`):

```bash
python -m pytest -v
```

Tests run on PostgreSQL in a separate `projecthub_test` database, created
automatically and built with the Alembic migrations. **The tests erase that
database**, so its name must end in `_test`. Set `TEST_DATABASE_URL` to use
a different server.

## Frontend

```bash
cd frontend
npm install
npm run dev
```

## API overview

All routes are under `/api/v1`. Apart from register and login, they need
an `Authorization: Bearer <token>` header.

| Area     | Routes                                                  |
| -------- | ------------------------------------------------------- |
| Users    | `POST /users/register`, `POST /users/login`, `GET /users/me` |
| Projects | `POST /projects/`, `GET /projects/{id}`                 |
| Members  | `GET`, `POST /projects/{id}/members`; `PATCH`, `DELETE /projects/{id}/members/{user_id}` |
| Tasks    | `GET`, `POST /tasks/`; `GET`, `PATCH`, `PUT`, `DELETE /tasks/{task_id}` (all take `?project_id=`); `PATCH /tasks/{task_id}/assignee`; `GET /tasks/assigned-to-me` |
| Notifications | `GET /notifications` (`?unread_only=`); `GET /notifications/unread-count`; `PATCH /notifications/read-all`; `GET`, `DELETE /notifications/{notification_id}`; `PATCH /notifications/{notification_id}/read` |
| Attachments   | `POST`, `GET /tasks/{task_id}/attachments`; `GET`, `DELETE /attachments/{attachment_id}`; `GET /attachments/{attachment_id}/download` |

## Project roles

| Action                  | Owner | Admin | Member | Viewer |
| ----------------------- | :---: | :---: | :----: | :----: |
| View project and tasks  |  Yes  |  Yes  |  Yes   |  Yes   |
| Create and edit tasks   |  Yes  |  Yes  |  Yes   |   No   |
| Upload attachments      |  Yes  |  Yes  |  Yes   |   No   |
| Delete attachments      |  Yes  |  Yes  |  Own   |   No   |
| Add members             |  Yes  | Yes*  |   No   |   No   |
| Change or remove members|  Yes  |  No   |   No   |   No   |

\* Admins cannot add other admins.

Non-members get `404 Project not found`.

## Deployment notes

- Failed logins are limited in memory, per process. Use a shared store if
  you run several workers.
- Behind a reverse proxy, configure Uvicorn's `--proxy-headers` and
  `--forwarded-allow-ips`, or all users may share one login limit, and set a
  request-body size limit to cap multipart upload buffering before auth.
- Deleting a task or project cascades attachment database rows only; files
  stored in `UPLOAD_DIR` are not swept automatically in v1.
- The database password in `docker-compose.yml` is for local use only.
