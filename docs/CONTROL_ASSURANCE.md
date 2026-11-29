# Control Assurance

## Scope

This document maps implemented security and audit controls to their enforcement points and automated evidence. It describes the current code paths; it is not a certification or a claim that the database audit tables are tamper-proof.

## Global and project-scoped authorization

**Control objective:** prevent users from performing actions unless their global role and, where applicable, their project membership role permit the operation.

**Enforcement:** the shared dependency factory in `app/api/deps.py` enforces global `UserRole` checks, including `require_admin`. Project visibility, management, and content-edit permissions are enforced by `ProjectService.assert_can_view`, `assert_can_manage`, and `assert_can_edit_content` in `app/services/project_service.py`. Task and project routers invoke these checks before calling mutating service methods.

**Relevant implementation:** `app/api/deps.py`, `app/models/user.py`, `app/models/project.py`, `app/services/project_service.py`, `app/api/v1/users.py`, `app/api/v1/projects.py`, `app/api/v1/tasks.py`.

**Test evidence:**
- `tests/test_control_assurance.py::test_member_cannot_access_global_admin_user_listing`
- `tests/test_control_assurance.py::test_viewer_cannot_update_task_and_denial_is_not_audited`
- Existing: `tests/test_projects.py::TestProjectCRUD::test_get_project_forbidden_for_non_member`
- Existing: `tests/test_projects.py::TestProjectCRUD::test_update_project_requires_manage_permission`
- Existing: `tests/test_tasks.py::TestTaskCRUD::test_viewer_cannot_create_task`

## Refresh-token rotation and revocation

**Control objective:** prevent reuse of a refresh token after it has been rotated or explicitly revoked.

**Enforcement:** `AuthService.issue_token_pair` persists each refresh token by its `jti`. `AuthService.refresh` checks that the token exists, is not revoked, and has not expired; it revokes the presented token before issuing a replacement pair. `AuthService.logout` revokes a still-active stored token.

**Relevant implementation:** `app/services/auth_service.py`, `app/models/user.py`, `app/repositories/user_repository.py`, `app/api/v1/auth.py`.

**Test evidence (already present; not duplicated):**
- `tests/test_auth.py::TestRefreshAndLogout::test_refresh_rotates_tokens` verifies that the prior token is rejected after rotation.
- `tests/test_auth.py::TestRefreshAndLogout::test_logout_revokes_refresh_token` verifies that a logged-out refresh token is rejected.
- `tests/test_auth.py::TestRefreshAndLogout::test_refresh_with_garbage_token_rejected` verifies malformed-token rejection.

## Request IDs and structured access logging

**Control objective:** correlate a request, its response, and log/audit records using one request identifier.

**Enforcement:** `RequestIdMiddleware` in `app/middleware/request_id.py` accepts an incoming `X-Request-ID` or generates a UUID, stores it on request state, and sets a context variable for the request. `AccessLogMiddleware` in `app/middleware/logging_middleware.py` emits a `request_completed` record with method, path, status, duration, and client. `RequestIdFilter` in `app/core/logging.py` injects the context value into log records; the configured formatter serializes records as JSON. `AuditService.record` now uses the active request context when a caller does not explicitly supply a request ID.

**Relevant implementation:** `app/middleware/request_id.py`, `app/middleware/logging_middleware.py`, `app/core/logging.py`, `app/services/audit_service.py`, `app/main.py`.

**Test evidence:**
- `tests/test_control_assurance.py::test_request_id_is_echoed_and_access_log_fields_are_structured`
- `tests/test_control_assurance.py::test_audit_event_captures_actor_action_resource_and_request_id`
- `tests/test_control_assurance.py::test_task_activity_feed_is_distinct_from_internal_audit_log`

## Task activity history and internal audit records

**Control objective:** keep the per-task history exposed to project members distinct from the platform-wide audit trail used for internal review.

**Enforcement:** `TaskService` writes typed `TaskActivity` rows to `task_activities` for supported task changes. The task activity endpoint returns that user-facing history. Separately, `AuditService` writes `AuditLog` rows to `audit_logs` with actor, action, resource, optional metadata, and request ID. These are different models, tables, and response contracts.

**Relevant implementation:** `app/models/activity.py`, `app/models/audit.py`, `app/services/task_service.py`, `app/services/comment_service.py`, `app/services/audit_service.py`, `app/api/v1/tasks.py`.

**Test evidence:**
- `tests/test_control_assurance.py::test_task_activity_feed_is_distinct_from_internal_audit_log`
- Existing: `tests/test_tasks.py::TestTaskCRUD::test_update_task_status_records_activity`

## Audit-event behavior

**Control objective:** successful audit-worthy service mutations should identify the actor, action, resource, and request that caused the event; rejected authorization attempts should not be represented as successful mutation events.

**Enforcement:** services call `AuditService.record` after their mutation work. The audit service records the actor/action/resource fields and now inherits the request ID from the request context unless explicitly overridden. Authorization checks in the API/service path precede task mutation and audit recording.

**Relevant implementation:** `app/services/audit_service.py`, `app/services/project_service.py`, `app/services/task_service.py`, `app/api/v1/projects.py`, `app/api/v1/tasks.py`.

**Test evidence:**
- `tests/test_control_assurance.py::test_audit_event_captures_actor_action_resource_and_request_id`
- `tests/test_control_assurance.py::test_viewer_cannot_update_task_and_denial_is_not_audited`
- `tests/test_control_assurance.py::test_task_activity_feed_is_distinct_from_internal_audit_log`

## Known gaps and limitations

- The audit table has no database trigger, append-only permission policy, or equivalent immutability control in this repository. Audit rows are not claimed to be immutable or tamper-proof.
- Audit coverage is not universal: project-member role changes in `app/api/v1/projects.py`, label mutations in `app/services/label_service.py`, comment updates in `app/services/comment_service.py`, and self-profile updates in `app/services/user_service.py` do not currently write audit records. Confirm the intended audit policy before extending coverage.
- Task activity events cover the activity types emitted by current service code; task title/description and label changes do not currently generate corresponding task activity rows.
- If audit recording occurs outside an HTTP request and no explicit request ID is provided, the request ID remains null. This is expected for paths without request context.
- The new tests exercise request-ID filter behavior and the fields supplied to access-log records; they do not assert the exact serialized JSON line written to stdout.
- Existing tests cover refresh rotation and logout revocation. This change deliberately reuses that evidence rather than adding duplicate cases.
