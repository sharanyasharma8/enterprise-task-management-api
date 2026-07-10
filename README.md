# Enterprise Task Management API

A production-grade, async task management backend built with FastAPI, PostgreSQL, Redis, and Celery. Designed as a realistic internal enterprise service: role-based access control, project/task/comment workflows, activity history, audit logging, caching, background jobs, and full test coverage.

## Stack

| Layer | Technology |
|---|---|
| Language / Runtime | Python 3.12 |
| Web framework | FastAPI (async) |
| Database | PostgreSQL 16, SQLAlchemy 2.0 (async), Alembic |
| Caching / broker | Redis 7 |
| Background jobs | Celery (worker + beat) |
| Auth | JWT (access + refresh, rotation & revocation) |
| Validation | Pydantic v2 |
| Testing | PyTest, pytest-asyncio, httpx, SQLite (in-memory) |
| Containerization | Docker, docker-compose |

## Architecture

The codebase follows a **feature-layered, Repository + Service architecture** with dependency injection via FastAPI's `Depends`:

```
API layer (FastAPI routers)
    │  validates input (Pydantic schemas), resolves auth/RBAC via Depends
    ▼
Service layer (business logic, RBAC checks, cache invalidation, audit logging)
    │
    ▼
Repository layer (SQLAlchemy queries, no business logic)
    │
    ▼
PostgreSQL (via async SQLAlchemy Core/ORM)
```

Cross-cutting concerns (request ID propagation, structured JSON logging, rate limiting, centralized exception handling) are implemented as ASGI middleware and FastAPI exception handlers, kept independent of business logic.

```mermaid
flowchart TD
    Client[Client] --> MW1[RequestIdMiddleware]
    MW1 --> MW2[AccessLogMiddleware]
    MW2 --> MW3[RateLimitMiddleware]
    MW3 --> Router[API Routers /api/v1/*]
    Router --> Deps[Dependencies: DB session, current_user, RBAC guards]
    Router --> Service[Service layer]
    Service --> Repo[Repository layer]
    Service --> Cache[(Redis cache)]
    Service --> Celery[Celery task queue]
    Repo --> DB[(PostgreSQL)]
    Celery --> Worker[Celery worker]
    Celery --> Beat[Celery beat - periodic jobs]
    Worker --> DB
    Service --> Audit[(audit_logs table)]

    subgraph Data Stores
        DB
        Cache
    end
```

### Design decisions

- **Repository + Service pattern**: repositories contain only persistence logic (queries, inserts, updates); services own business rules, authorization checks, cache invalidation, and orchestration. Routers stay thin — they parse input, call a service, and shape the response.
- **RBAC has two layers**: a global `UserRole` (`admin` / `manager` / `member`) and a project-scoped `ProjectMemberRole` (`owner` / `contributor` / `viewer`). Admins bypass project-level checks; managers can edit content anywhere; regular members are gated by their project membership role.
- **JWT access + refresh with rotation**: refresh tokens are persisted (by `jti`) so they can be revoked; every refresh call revokes the used token and issues a new pair (rotation), preventing replay of a stolen refresh token after its first reuse.
- **Cross-dialect UUID type** (`app/db/types.py`): a `TypeDecorator` stores native `UUID` on PostgreSQL and falls back to `CHAR(36)` elsewhere, so the exact same models run against PostgreSQL in production and SQLite in the test suite — no test-only model duplication.
- **Read-through Redis caching** for expensive/frequently-read project and task data, invalidated explicitly by the service layer on writes (cache-aside pattern).
- **Append-only task activity log** (`task_activities`) separate from the global `audit_logs` table: the former is a user-facing history feed per task; the latter is an internal, admin-facing security/compliance trail across all resource types.
- **Centralized exception hierarchy** (`AppError` and subclasses) mapped to HTTP status codes in one place, so route handlers raise domain errors (`NotFoundError`, `ConflictError`, ...) instead of constructing `HTTPException` ad hoc.

## Entity-Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ PROJECT : owns
    USER ||--o{ PROJECT_MEMBER : "is a member via"
    USER ||--o{ REFRESH_TOKEN : has
    USER ||--o{ TASK : "assigned to"
    USER ||--o{ TASK : "created"
    USER ||--o{ COMMENT : authors
    PROJECT ||--o{ PROJECT_MEMBER : has
    PROJECT ||--o{ TASK : contains
    PROJECT ||--o{ LABEL : defines
    TASK ||--o{ COMMENT : has
    TASK ||--o{ TASK_ACTIVITY : logs
    TASK }o--o{ LABEL : "tagged with"

    USER {
        uuid id PK
        string email
        string full_name
        string hashed_password
        enum role
        bool is_active
    }
    PROJECT {
        uuid id PK
        string name
        text description
        bool is_archived
        uuid owner_id FK
    }
    PROJECT_MEMBER {
        uuid id PK
        uuid project_id FK
        uuid user_id FK
        enum role
    }
    TASK {
        uuid id PK
        uuid project_id FK
        string title
        text description
        enum status
        enum priority
        uuid assignee_id FK
        uuid created_by_id FK
        datetime due_date
    }
    LABEL {
        uuid id PK
        uuid project_id FK
        string name
        string color
    }
    COMMENT {
        uuid id PK
        uuid task_id FK
        uuid author_id FK
        text body
    }
    TASK_ACTIVITY {
        uuid id PK
        uuid task_id FK
        uuid actor_id FK
        enum activity_type
        json payload
    }
    REFRESH_TOKEN {
        uuid id PK
        uuid user_id FK
        string jti
        datetime expires_at
        datetime revoked_at
    }
    AUDIT_LOG {
        uuid id PK
        uuid actor_id
        string action
        string resource_type
        string resource_id
        json metadata
    }
```

## Getting Started

```bash
cp .env.example .env
# generate a real secret and drop it into .env:
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

docker compose up --build
```

This starts, in order: `db` (Postgres) and `redis`, then a one-shot `migrate` service that runs `alembic upgrade head`, then `api` (FastAPI on `:8000`), `worker` (Celery worker), and `beat` (Celery scheduler).

- API docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

### Running tests locally (no Docker required)

The test suite runs against an in-memory SQLite database and does not require PostgreSQL — only a reachable Redis instance (used by the rate-limit middleware and cache service).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest
```

### Generating new migrations

```bash
alembic revision --autogenerate -m "describe your change"
alembic upgrade head
```

## API Overview

All endpoints are versioned under `/api/v1`. Full interactive documentation is available at `/docs` (Swagger) and `/redoc`.

| Method | Path | Description | Auth |
|---|---|---|---|
| POST | `/auth/register` | Register a new account | — |
| POST | `/auth/login` | Log in, receive access + refresh tokens | — |
| POST | `/auth/refresh` | Rotate a refresh token for a new pair | — |
| POST | `/auth/logout` | Revoke a refresh token | — |
| POST | `/auth/password-reset/request` | Request a password reset (mocked) | — |
| POST | `/auth/password-reset/confirm` | Confirm a password reset | — |
| GET | `/auth/me` | Get the current user | ✓ |
| GET | `/users/me` | Get own profile | ✓ |
| PATCH | `/users/me` | Update own profile | ✓ |
| GET | `/users` | List all users | Admin |
| GET | `/users/{id}` | Get a user by ID | Admin |
| PATCH | `/users/{id}/role` | Change a user's role | Admin |
| DELETE | `/users/{id}` | Deactivate a user | Admin |
| POST | `/projects` | Create a project | ✓ |
| GET | `/projects` | List visible projects (paginated) | ✓ |
| GET | `/projects/{id}` | Get project detail | Member/Admin |
| PATCH | `/projects/{id}` | Update a project | Owner/Admin |
| DELETE | `/projects/{id}` | Delete a project | Owner/Admin |
| GET | `/projects/{id}/members` | List project members | Member/Admin |
| POST | `/projects/{id}/members` | Add a member | Owner/Admin |
| PATCH | `/projects/{id}/members/{user_id}` | Change a member's role | Owner/Admin |
| DELETE | `/projects/{id}/members/{user_id}` | Remove a member | Owner/Admin |
| GET | `/projects/{id}/labels` | List labels | Member/Admin |
| POST | `/projects/{id}/labels` | Create a label | Contributor+ |
| PATCH | `/projects/{id}/labels/{label_id}` | Update a label | Contributor+ |
| DELETE | `/projects/{id}/labels/{label_id}` | Delete a label | Contributor+ |
| POST | `/projects/{id}/tasks` | Create a task | Contributor+ |
| GET | `/projects/{id}/tasks` | List/filter/sort/paginate tasks | Member/Admin |
| GET | `/tasks/{id}` | Get task detail | Member/Admin |
| PATCH | `/tasks/{id}` | Update a task (status, priority, assignee, labels, due date) | Contributor+ |
| DELETE | `/tasks/{id}` | Delete a task | Contributor+ |
| GET | `/tasks/{id}/activity` | Task activity history | Member/Admin |
| GET | `/tasks/{id}/comments` | List comments (paginated) | Member/Admin |
| POST | `/tasks/{id}/comments` | Add a comment | Member/Admin |
| PATCH | `/comments/{id}` | Edit own comment | Author/Admin |
| DELETE | `/comments/{id}` | Delete own comment | Author/Admin |
| GET | `/health` | Liveness/readiness check (DB + Redis) | — |

Task listing supports: `status`, `priority`, `assignee_id`, `label_id`, `search` (title/description), `sort_by` (`created_at`, `updated_at`, `due_date`, `priority`, `title`, `status`), `sort_order` (`asc`/`desc`), and `page`/`page_size` pagination.

## Response envelope

Successful responses are either a raw resource, or a `PaginatedResponse` envelope:

```json
{
  "success": true,
  "data": [ ... ],
  "pagination": { "page": 1, "page_size": 20, "total_items": 42, "total_pages": 3, "has_next": true, "has_previous": false }
}
```

Errors always follow a consistent shape, tagged with the originating request ID:

```json
{
  "success": false,
  "error": { "code": "not_found", "message": "Task not found.", "details": {} },
  "request_id": "1536084c-7f38-4090-bab1-f7cc2c6ae658"
}
```

## Security notes

- Passwords are hashed with bcrypt (via passlib).
- Access tokens are short-lived (15 min default); refresh tokens are long-lived (7 days default) but persisted and revocable.
- Rate limiting is enforced per-client (by auth header or IP) via a Redis fixed-window counter, returning `429` with a `Retry-After` header once exceeded.
- All mutating audit-worthy actions are recorded to `audit_logs` with the acting user, action, resource, and request ID.
- CORS, secret key, and all tunable limits are environment-configured — see `.env.example`.
