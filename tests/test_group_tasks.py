import pytest

from app import models


@pytest.fixture
def group_with_members(auth_client_user1, auth_client_user2, user2):
    """Create a group owned by user1 and add user2 as a regular member."""
    group_response = auth_client_user1.post(
        "/groups/",
        json={"name": "Sprint Team", "description": "Sprint tasks"},
    )
    assert group_response.status_code == 201, group_response.text
    group_id = group_response.json()["id"]

    invitation = auth_client_user1.post(
        f"/groups/{group_id}/invite",
        json={"email": user2.email},
    )
    assert invitation.status_code == 201, invitation.text

    accepted = auth_client_user2.patch(
        f"/groups/invitations/{invitation.json()['id']}/respond",
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200, accepted.text
    return group_id


def create_group_task(client, group_id, assignee_ids, **extra):
    payload = {
        "title": "Shared task",
        "description": "A task assigned to multiple members",
        "assignee_ids": assignee_ids,
        **extra,
    }
    response = client.post(f"/groups/{group_id}/tasks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def add_regular_member(db, group_id, user_id):
    membership = models.Members(
        group_id=group_id,
        user_id=user_id,
        role=models.Role.member,
    )
    db.add(membership)
    db.commit()
    return membership


def test_create_group_task_with_multiple_assignees_and_permissions(
    auth_client_user1,
    auth_client_user2,
    auth_client_user3,
    user1,
    user2,
    user3,
    group_with_members,
):
    group_id = group_with_members

    forbidden = auth_client_user2.post(
        f"/groups/{group_id}/tasks",
        json={"title": "Member task", "assignee_ids": [user2.id]},
    )
    assert forbidden.status_code == 403

    invalid = auth_client_user1.post(
        f"/groups/{group_id}/tasks",
        json={"title": "Invalid assignment", "assignee_ids": [user2.id, user3.id]},
    )
    assert invalid.status_code == 400

    created = create_group_task(
        auth_client_user1,
        group_id,
        [user1.id, user2.id],
        title="Backend API",
        priority="high",
    )
    assert created["title"] == "Backend API"
    assert created["group_id"] == group_id
    assert created["completed"] is False
    assert {item["user_id"] for item in created["assignees"]} == {user1.id, user2.id}
    assert {item["username"] for item in created["assignees"]} == {"alice", "bob"}
    assert all(item["completed"] is False for item in created["assignees"])

    duplicate = auth_client_user1.post(
        f"/groups/{group_id}/tasks",
        json={"title": "Duplicate", "assignee_ids": [user2.id, user2.id]},
    )
    assert duplicate.status_code == 422


def test_group_task_visibility_and_my_tasks(
    auth_client_user1,
    auth_client_user2,
    auth_client_user3,
    user1,
    user2,
    user3,
    group_with_members,
):
    group_id = group_with_members
    owner_task = create_group_task(auth_client_user1, group_id, [user1.id], title="Owner task")
    shared_task = create_group_task(
        auth_client_user1, group_id, [user1.id, user2.id], title="Shared task"
    )

    owner_list = auth_client_user1.get(f"/groups/{group_id}/tasks")
    assert owner_list.status_code == 200
    assert {task["id"] for task in owner_list.json()} == {
        owner_task["id"], shared_task["id"]
    }

    member_list = auth_client_user2.get(f"/groups/{group_id}/tasks")
    assert member_list.status_code == 200
    assert [task["id"] for task in member_list.json()] == [shared_task["id"]]

    my_tasks = auth_client_user2.get(f"/groups/{group_id}/my-tasks")
    assert my_tasks.status_code == 200
    assert [task["id"] for task in my_tasks.json()] == [shared_task["id"]]

    outsider = auth_client_user3.get(f"/groups/{group_id}/tasks")
    assert outsider.status_code == 403


def test_get_single_group_task_authorization(
    auth_client_user1,
    auth_client_user2,
    auth_client_user3,
    user1,
    user2,
    user3,
    group_with_members,
    db,
):
    group_id = group_with_members
    add_regular_member(db, group_id, user3.id)
    task = create_group_task(auth_client_user1, group_id, [user2.id], title="Private task")
    task_id = task["id"]

    owner_response = auth_client_user1.get(f"/groups/{group_id}/tasks/{task_id}")
    assert owner_response.status_code == 200

    assignee_response = auth_client_user2.get(f"/groups/{group_id}/tasks/{task_id}")
    assert assignee_response.status_code == 200

    unassigned_response = auth_client_user3.get(f"/groups/{group_id}/tasks/{task_id}")
    assert unassigned_response.status_code == 403


def test_owner_patch_adds_removes_and_preserves_assignment_progress(
    auth_client_user1,
    auth_client_user2,
    user1,
    user2,
    group_with_members,
    db,
):
    group_id = group_with_members
    task = create_group_task(
        auth_client_user1, group_id, [user1.id, user2.id], title="Release"
    )
    task_id = task["id"]

    # User2 completes their own assignment first.
    completed = auth_client_user2.patch(
        f"/groups/{group_id}/tasks/{task_id}/my-assignment",
        json={"completed": True},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed"] is False

    # Retain user2 and add the owner; retained progress must survive.
    updated = auth_client_user1.patch(
        f"/groups/{group_id}/tasks/{task_id}",
        json={"title": "Release v2", "assignee_ids": [user1.id, user2.id]},
    )
    assert updated.status_code == 200, updated.text
    assignment_states = {item["user_id"]: item["completed"] for item in updated.json()["assignees"]}
    assert assignment_states == {user1.id: False, user2.id: True}
    assert updated.json()["completed"] is False

    # Remove user2; their assignment row should be removed.
    reassigned = auth_client_user1.patch(
        f"/groups/{group_id}/tasks/{task_id}",
        json={"assignee_ids": [user1.id]},
    )
    assert reassigned.status_code == 200, reassigned.text
    assert [item["user_id"] for item in reassigned.json()["assignees"]] == [user1.id]
    assert reassigned.json()["completed"] is False

    assignments_in_db = db.query(models.GroupTaskAssignment).filter(
        models.GroupTaskAssignment.task_id == task_id
    ).all()
    assert [item.user_id for item in assignments_in_db] == [user1.id]


def test_only_assignee_can_update_own_completion_and_aggregate_status(
    auth_client_user1,
    auth_client_user2,
    auth_client_user3,
    user1,
    user2,
    user3,
    group_with_members,
    db,
):
    group_id = group_with_members
    add_regular_member(db, group_id, user3.id)
    task = create_group_task(
        auth_client_user1, group_id, [user1.id, user2.id], title="Finish sprint"
    )
    task_id = task["id"]

    # Regular members cannot edit task metadata or assignments.
    forbidden_patch = auth_client_user2.patch(
        f"/groups/{group_id}/tasks/{task_id}",
        json={"title": "Unauthorized title"},
    )
    assert forbidden_patch.status_code == 403

    user2_done = auth_client_user2.patch(
        f"/groups/{group_id}/tasks/{task_id}/my-assignment",
        json={"completed": True},
    )
    assert user2_done.status_code == 200
    assert user2_done.json()["completed"] is False

    user1_done = auth_client_user1.patch(
        f"/groups/{group_id}/tasks/{task_id}/my-assignment",
        json={"completed": True},
    )
    assert user1_done.status_code == 200
    assert user1_done.json()["completed"] is True
    assert all(item["completed"] for item in user1_done.json()["assignees"])

    # A group member who is not assigned cannot update this task.
    user3_done = auth_client_user3.patch(
        f"/groups/{group_id}/tasks/{task_id}/my-assignment",
        json={"completed": True},
    )
    assert user3_done.status_code == 403


def test_invalid_reassignment_and_owner_only_delete(
    auth_client_user1,
    auth_client_user2,
    user1,
    user2,
    group_with_members,
):
    group_id = group_with_members
    task = create_group_task(auth_client_user1, group_id, [user2.id], title="Deploy")
    task_id = task["id"]

    invalid = auth_client_user1.patch(
        f"/groups/{group_id}/tasks/{task_id}",
        json={"assignee_ids": [999999]},
    )
    assert invalid.status_code == 400

    member_delete = auth_client_user2.delete(f"/groups/{group_id}/tasks/{task_id}")
    assert member_delete.status_code == 403

    owner_delete = auth_client_user1.delete(f"/groups/{group_id}/tasks/{task_id}")
    assert owner_delete.status_code == 200
    assert owner_delete.json()["message"] == "Task deleted successfully"


def test_admin_can_create_list_get_and_update_but_not_delete(
    auth_client_user1,
    auth_client_user2,
    user1,
    user2,
    group_with_members,
    db,
):
    group_id = group_with_members
    membership = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == user2.id,
    ).first()
    membership.role = models.Role.admin
    db.commit()

    created = create_group_task(
        auth_client_user2, group_id, [user1.id, user2.id], title="Admin-created"
    )
    task_id = created["id"]

    assert auth_client_user2.get(f"/groups/{group_id}/tasks").status_code == 200
    assert auth_client_user2.get(f"/groups/{group_id}/tasks/{task_id}").status_code == 200

    updated = auth_client_user2.patch(
        f"/groups/{group_id}/tasks/{task_id}",
        json={"description": "Updated by admin"},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Updated by admin"

    deleted = auth_client_user2.delete(f"/groups/{group_id}/tasks/{task_id}")
    assert deleted.status_code == 403


def test_group_subtask_lifecycle_uses_assignment_authorization(
    auth_client_user1,
    auth_client_user2,
    auth_client_user3,
    user1,
    user2,
    user3,
    group_with_members,
    db,
):
    group_id = group_with_members
    add_regular_member(db, group_id, user3.id)
    task = create_group_task(
        auth_client_user1, group_id, [user1.id, user2.id], title="Build UI"
    )
    task_id = task["id"]

    outsider_create = auth_client_user3.post(
        f"/groups/{group_id}/tasks/{task_id}/subtasks",
        json={"title": "Not allowed"},
    )
    assert outsider_create.status_code == 403

    assignee_create = auth_client_user2.post(
        f"/groups/{group_id}/tasks/{task_id}/subtasks",
        json={"title": "Build Navbar", "description": "Navigation links"},
    )
    assert assignee_create.status_code == 201, assignee_create.text
    subtask_id = assignee_create.json()["id"]

    assignee_view = auth_client_user2.get(
        f"/groups/{group_id}/tasks/{task_id}/subtasks"
    )
    assert assignee_view.status_code == 200
    assert len(assignee_view.json()) == 1

    other_assignee_view = auth_client_user1.get(
        f"/groups/{group_id}/tasks/{task_id}/subtasks"
    )
    assert other_assignee_view.status_code == 200

    unassigned_view = auth_client_user3.get(
        f"/groups/{group_id}/tasks/{task_id}/subtasks"
    )
    assert unassigned_view.status_code == 403

    update = auth_client_user2.patch(
        f"/groups/{group_id}/tasks/subtasks/{subtask_id}",
        json={"completed": True, "title": "Navbar complete"},
    )
    assert update.status_code == 200, update.text
    assert update.json()["completed"] is True

    unassigned_delete = auth_client_user3.delete(
        f"/groups/{group_id}/tasks/subtasks/{subtask_id}"
    )
    assert unassigned_delete.status_code == 403

    assignee_delete = auth_client_user2.delete(
        f"/groups/{group_id}/tasks/subtasks/{subtask_id}"
    )
    assert assignee_delete.status_code == 200

    # Recreate one subtask and verify deleting its parent cascades.
    second_subtask = auth_client_user1.post(
        f"/groups/{group_id}/tasks/{task_id}/subtasks",
        json={"title": "Second subtask"},
    )
    assert second_subtask.status_code == 201
    second_id = second_subtask.json()["id"]

    deleted_task = auth_client_user1.delete(f"/groups/{group_id}/tasks/{task_id}")
    assert deleted_task.status_code == 200
    assert db.query(models.GroupSubtask).filter(
        models.GroupSubtask.id == second_id
    ).first() is None
