"""Focused regression tests for authorization, request context, and audit controls."""

import uuid
from logging import LogRecord

from sqlalchemy import select

from app.core.logging import RequestIdFilter, request_id_ctx_var
from app.middleware.logging_middleware import logger as access_logger
from app.models.activity import TaskActivity
from app.models.audit import AuditLog


async def _create_project(client, headers, name="Control Assurance Project"):
    response = await client.post(
        "/api/v1/projects",
        json={"name": name},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create_task(client, project_id, headers, title="Control assurance task"):
    response = await client.post(
        f"/api/v1/projects/{project_id}/tasks",
        json={"title": title},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_member_cannot_access_global_admin_user_listing(client, register_user):
    """Global member role must not pass the admin-only user-list dependency."""
    _, headers = await register_user(email="global-rbac-member@example.com")

    response = await client.get("/api/v1/users", headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "authorization_error"


async def test_viewer_cannot_update_task_and_denial_is_not_audited(
    client, register_user, db_session_maker
):
    """A viewer cannot mutate task content or create a success-shaped audit event."""
    owner_body, owner_headers = await register_user(email="control-owner@example.com")
    viewer_body, viewer_headers = await register_user(email="control-viewer@example.com")
    project_id = await _create_project(client, owner_headers)
    task_id = await _create_task(client, project_id, owner_headers)

    add_member = await client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": viewer_body["user"]["id"], "role": "viewer"},
        headers=owner_headers,
    )
    assert add_member.status_code == 201

    denied = await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "in_progress"},
        headers=viewer_headers,
    )
    assert denied.status_code == 403

    unchanged = await client.get(f"/api/v1/tasks/{task_id}", headers=owner_headers)
    assert unchanged.status_code == 200
    assert unchanged.json()["status"] == "todo"

    async with db_session_maker() as session:
        successful_events = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.action == "task.updated",
                    AuditLog.resource_type == "task",
                    AuditLog.resource_id == task_id,
                )
            )
        ).scalars().all()

    assert successful_events == []


async def test_audit_event_captures_actor_action_resource_and_request_id(
    client, register_user, db_session_maker
):
    """A successful mutation records the caller, operation, target, and request context."""
    actor_body, headers = await register_user(email="audit-actor@example.com")
    project_id = await _create_project(client, headers)
    request_id = str(uuid.uuid4())

    response = await client.patch(
        f"/api/v1/projects/{project_id}",
        json={"name": "Audited project update"},
        headers={**headers, "X-Request-ID": request_id},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id

    async with db_session_maker() as session:
        audit = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.action == "project.updated",
                    AuditLog.resource_type == "project",
                    AuditLog.resource_id == project_id,
                )
            )
        ).scalar_one()

    assert audit.actor_id == uuid.UUID(actor_body["user"]["id"])
    assert audit.action == "project.updated"
    assert audit.resource_type == "project"
    assert audit.resource_id == project_id
    assert audit.request_id == request_id


async def test_task_activity_feed_is_distinct_from_internal_audit_log(
    client, register_user, db_session_maker
):
    """User-facing task history and platform audit records use separate stores/contracts."""
    actor_body, headers = await register_user(email="activity-audit-actor@example.com")
    project_id = await _create_project(client, headers)
    create_request_id = str(uuid.uuid4())
    update_request_id = str(uuid.uuid4())

    task_id = await _create_task(
        client,
        project_id,
        {**headers, "X-Request-ID": create_request_id},
    )
    update = await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "in_progress"},
        headers={**headers, "X-Request-ID": update_request_id},
    )
    assert update.status_code == 200

    activity_response = await client.get(f"/api/v1/tasks/{task_id}/activity", headers=headers)
    assert activity_response.status_code == 200
    activity_items = activity_response.json()
    assert {item["activity_type"] for item in activity_items} == {"created", "status_changed"}
    assert all("action" not in item and "request_id" not in item for item in activity_items)

    async with db_session_maker() as session:
        activity_rows = (
            await session.execute(
                select(TaskActivity).where(TaskActivity.task_id == uuid.UUID(task_id))
            )
        ).scalars().all()
        audit_rows = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.resource_type == "task",
                    AuditLog.resource_id == task_id,
                )
            )
        ).scalars().all()

    assert {row.activity_type.value for row in activity_rows} == {"created", "status_changed"}
    audit_by_action = {row.action: row for row in audit_rows}
    assert set(audit_by_action) == {"task.created", "task.updated"}
    assert all(row.actor_id == uuid.UUID(actor_body["user"]["id"]) for row in audit_rows)
    assert audit_by_action["task.created"].request_id == create_request_id
    assert audit_by_action["task.updated"].request_id == update_request_id


async def test_request_id_is_echoed_and_access_log_fields_are_structured(
    client, register_user, monkeypatch
):
    """The request ID middleware and structured access logger expose expected context."""
    _, headers = await register_user(email="request-context@example.com")
    request_id = str(uuid.uuid4())
    captured = []

    def capture_info(message, *args, **kwargs):
        captured.append((message, kwargs.get("extra", {})))

    monkeypatch.setattr(access_logger, "info", capture_info)

    response = await client.get(
        "/api/v1/auth/me",
        headers={**headers, "X-Request-ID": request_id},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id

    message, fields = next(
        (message, fields)
        for message, fields in captured
        if message == "request_completed" and fields.get("path") == "/api/v1/auth/me"
    )
    assert message == "request_completed"
    assert fields["method"] == "GET"
    assert fields["status_code"] == 200
    assert isinstance(fields["duration_ms"], (int, float))
    assert "client" in fields

    token = request_id_ctx_var.set(request_id)
    try:
        record = LogRecord(
            name="app.access",
            level=20,
            pathname=__file__,
            lineno=1,
            msg="request_completed",
            args=(),
            exc_info=None,
        )
        assert RequestIdFilter().filter(record)
        assert record.request_id == request_id
    finally:
        request_id_ctx_var.reset(token)
