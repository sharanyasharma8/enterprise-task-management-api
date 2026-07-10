"""Tests for task CRUD, filtering/sorting, comments, and activity history."""


async def _create_project(client, headers, name="Test Project"):
    resp = await client.post("/api/v1/projects", json={"name": name}, headers=headers)
    assert resp.status_code == 201
    return resp.json()["id"]


class TestTaskCRUD:
    async def test_create_task(self, client, register_user):
        _, headers = await register_user(email="t1@example.com")
        project_id = await _create_project(client, headers)

        response = await client.post(
            f"/api/v1/projects/{project_id}/tasks",
            json={"title": "Write docs", "priority": "high"},
            headers=headers,
        )
        assert response.status_code == 201
        body = response.json()
        assert body["title"] == "Write docs"
        assert body["priority"] == "high"
        assert body["status"] == "todo"

    async def test_update_task_status_records_activity(self, client, register_user):
        _, headers = await register_user(email="t2@example.com")
        project_id = await _create_project(client, headers)
        create_resp = await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Ship feature"}, headers=headers
        )
        task_id = create_resp.json()["id"]

        update_resp = await client.patch(
            f"/api/v1/tasks/{task_id}", json={"status": "in_progress"}, headers=headers
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["status"] == "in_progress"

        activity_resp = await client.get(f"/api/v1/tasks/{task_id}/activity", headers=headers)
        assert activity_resp.status_code == 200
        types = [a["activity_type"] for a in activity_resp.json()]
        assert "created" in types
        assert "status_changed" in types

    async def test_delete_task(self, client, register_user):
        _, headers = await register_user(email="t3@example.com")
        project_id = await _create_project(client, headers)
        create_resp = await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Temp task"}, headers=headers
        )
        task_id = create_resp.json()["id"]

        delete_resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=headers)
        assert delete_resp.status_code == 200

        get_resp = await client.get(f"/api/v1/tasks/{task_id}", headers=headers)
        assert get_resp.status_code == 404

    async def test_viewer_cannot_create_task(self, client, register_user):
        owner_body, headers_owner = await register_user(email="t4-owner@example.com")
        viewer_body, headers_viewer = await register_user(email="t4-viewer@example.com")
        project_id = await _create_project(client, headers_owner)

        await client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": viewer_body["user"]["id"], "role": "viewer"},
            headers=headers_owner,
        )

        response = await client.post(
            f"/api/v1/projects/{project_id}/tasks",
            json={"title": "Should fail"},
            headers=headers_viewer,
        )
        assert response.status_code == 403


class TestTaskFilteringAndPagination:
    async def test_filter_by_status(self, client, register_user):
        _, headers = await register_user(email="t5@example.com")
        project_id = await _create_project(client, headers)

        await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Todo task"}, headers=headers
        )
        done_resp = await client.post(
            f"/api/v1/projects/{project_id}/tasks",
            json={"title": "Done task", "status": "done"},
            headers=headers,
        )
        assert done_resp.status_code == 201

        response = await client.get(
            f"/api/v1/projects/{project_id}/tasks", params={"status": "done"}, headers=headers
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert len(data) == 1
        assert data[0]["title"] == "Done task"

    async def test_search_by_title(self, client, register_user):
        _, headers = await register_user(email="t6@example.com")
        project_id = await _create_project(client, headers)

        await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Fix login bug"}, headers=headers
        )
        await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Write changelog"}, headers=headers
        )

        response = await client.get(
            f"/api/v1/projects/{project_id}/tasks", params={"search": "login"}, headers=headers
        )
        data = response.json()["data"]
        assert len(data) == 1
        assert "login" in data[0]["title"].lower()

    async def test_pagination_meta(self, client, register_user):
        _, headers = await register_user(email="t7@example.com")
        project_id = await _create_project(client, headers)

        for i in range(5):
            await client.post(
                f"/api/v1/projects/{project_id}/tasks",
                json={"title": f"Task {i}"},
                headers=headers,
            )

        response = await client.get(
            f"/api/v1/projects/{project_id}/tasks",
            params={"page": 1, "page_size": 2},
            headers=headers,
        )
        body = response.json()
        assert len(body["data"]) == 2
        assert body["pagination"]["total_items"] == 5
        assert body["pagination"]["total_pages"] == 3
        assert body["pagination"]["has_next"] is True
        assert body["pagination"]["has_previous"] is False


class TestComments:
    async def test_add_comment_to_task(self, client, register_user):
        _, headers = await register_user(email="c1@example.com")
        project_id = await _create_project(client, headers)
        task_resp = await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Task with comments"}, headers=headers
        )
        task_id = task_resp.json()["id"]

        comment_resp = await client.post(
            f"/api/v1/tasks/{task_id}/comments", json={"body": "Looks good!"}, headers=headers
        )
        assert comment_resp.status_code == 201
        assert comment_resp.json()["body"] == "Looks good!"

        list_resp = await client.get(f"/api/v1/tasks/{task_id}/comments", headers=headers)
        assert list_resp.status_code == 200
        assert list_resp.json()["pagination"]["total_items"] == 1

    async def test_only_author_or_admin_can_edit_comment(self, client, register_user):
        owner_body, headers_owner = await register_user(email="c2-owner@example.com")
        other_body, headers_other = await register_user(email="c2-other@example.com")
        project_id = await _create_project(client, headers_owner)

        await client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": other_body["user"]["id"], "role": "contributor"},
            headers=headers_owner,
        )

        task_resp = await client.post(
            f"/api/v1/projects/{project_id}/tasks", json={"title": "Shared task"}, headers=headers_owner
        )
        task_id = task_resp.json()["id"]

        comment_resp = await client.post(
            f"/api/v1/tasks/{task_id}/comments", json={"body": "Original"}, headers=headers_owner
        )
        comment_id = comment_resp.json()["id"]

        edit_attempt = await client.patch(
            f"/api/v1/comments/{comment_id}", json={"body": "Hijacked"}, headers=headers_other
        )
        assert edit_attempt.status_code == 403

        valid_edit = await client.patch(
            f"/api/v1/comments/{comment_id}", json={"body": "Updated"}, headers=headers_owner
        )
        assert valid_edit.status_code == 200
        assert valid_edit.json()["body"] == "Updated"
