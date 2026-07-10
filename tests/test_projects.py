"""Tests for project CRUD, membership, and access control."""


class TestProjectCRUD:
    async def test_create_project(self, client, register_user):
        _, headers = await register_user()
        response = await client.post(
            "/api/v1/projects",
            json={"name": "Launch Plan", "description": "Q3 launch"},
            headers=headers,
        )
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Launch Plan"
        assert body["member_count"] == 1

    async def test_list_projects_only_shows_visible_ones(self, client, register_user):
        _, headers_a = await register_user(email="owner-a@example.com")
        _, headers_b = await register_user(email="owner-b@example.com")

        await client.post("/api/v1/projects", json={"name": "A's Project"}, headers=headers_a)
        await client.post("/api/v1/projects", json={"name": "B's Project"}, headers=headers_b)

        response = await client.get("/api/v1/projects", headers=headers_a)
        names = [p["name"] for p in response.json()["data"]]
        assert "A's Project" in names
        assert "B's Project" not in names

    async def test_get_project_forbidden_for_non_member(self, client, register_user):
        _, headers_owner = await register_user(email="owner-c@example.com")
        _, headers_other = await register_user(email="outsider@example.com")

        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Private Project"}, headers=headers_owner
        )
        project_id = create_resp.json()["id"]

        response = await client.get(f"/api/v1/projects/{project_id}", headers=headers_other)
        assert response.status_code == 403

    async def test_update_project_requires_manage_permission(self, client, register_user):
        _, headers_owner = await register_user(email="owner-d@example.com")
        _, headers_other = await register_user(email="outsider2@example.com")

        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Owned Project"}, headers=headers_owner
        )
        project_id = create_resp.json()["id"]

        response = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Renamed"},
            headers=headers_other,
        )
        assert response.status_code == 403

        response_owner = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Renamed By Owner"},
            headers=headers_owner,
        )
        assert response_owner.status_code == 200
        assert response_owner.json()["name"] == "Renamed By Owner"

    async def test_delete_project(self, client, register_user):
        _, headers = await register_user(email="owner-e@example.com")
        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Temp Project"}, headers=headers
        )
        project_id = create_resp.json()["id"]

        delete_resp = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
        assert delete_resp.status_code == 200

        get_resp = await client.get(f"/api/v1/projects/{project_id}", headers=headers)
        assert get_resp.status_code == 404


class TestProjectMembership:
    async def test_add_and_remove_member(self, client, register_user):
        owner_body, headers_owner = await register_user(email="owner-f@example.com")
        member_body, headers_member = await register_user(email="member-f@example.com")

        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Team Project"}, headers=headers_owner
        )
        project_id = create_resp.json()["id"]

        add_resp = await client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": member_body["user"]["id"], "role": "contributor"},
            headers=headers_owner,
        )
        assert add_resp.status_code == 201

        # The new member can now view the project.
        view_resp = await client.get(f"/api/v1/projects/{project_id}", headers=headers_member)
        assert view_resp.status_code == 200

        remove_resp = await client.delete(
            f"/api/v1/projects/{project_id}/members/{member_body['user']['id']}",
            headers=headers_owner,
        )
        assert remove_resp.status_code == 200

        view_after_removal = await client.get(
            f"/api/v1/projects/{project_id}", headers=headers_member
        )
        assert view_after_removal.status_code == 403

    async def test_cannot_remove_owner_from_membership(self, client, register_user):
        owner_body, headers_owner = await register_user(email="owner-g@example.com")
        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Solo Project"}, headers=headers_owner
        )
        project_id = create_resp.json()["id"]

        response = await client.delete(
            f"/api/v1/projects/{project_id}/members/{owner_body['user']['id']}",
            headers=headers_owner,
        )
        assert response.status_code == 409


class TestLabels:
    async def test_create_and_list_labels(self, client, register_user):
        _, headers = await register_user(email="owner-h@example.com")
        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Labeled Project"}, headers=headers
        )
        project_id = create_resp.json()["id"]

        label_resp = await client.post(
            f"/api/v1/projects/{project_id}/labels",
            json={"name": "bug", "color": "#FF0000"},
            headers=headers,
        )
        assert label_resp.status_code == 201

        list_resp = await client.get(f"/api/v1/projects/{project_id}/labels", headers=headers)
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 1

    async def test_duplicate_label_name_conflicts(self, client, register_user):
        _, headers = await register_user(email="owner-i@example.com")
        create_resp = await client.post(
            "/api/v1/projects", json={"name": "Dup Label Project"}, headers=headers
        )
        project_id = create_resp.json()["id"]

        await client.post(
            f"/api/v1/projects/{project_id}/labels",
            json={"name": "urgent", "color": "#FF0000"},
            headers=headers,
        )
        dup_resp = await client.post(
            f"/api/v1/projects/{project_id}/labels",
            json={"name": "urgent", "color": "#00FF00"},
            headers=headers,
        )
        assert dup_resp.status_code == 409
