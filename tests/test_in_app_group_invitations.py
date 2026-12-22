"""Regression tests for the registered-user, in-app group invitation flow."""

from app import models


def _create_group(client, name="Invitation test group"):
    response = client.post(
        "/groups/",
        json={"name": name, "description": "Invitation test"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _send_invitation(client, group_id, email, role="member"):
    return client.post(
        f"/groups/{group_id}/invite",
        json={"email": email, "role": role},
    )


def test_invitation_appears_in_recipient_inbox(
    auth_client_user1, auth_client_user2, user2
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)

    assert created.status_code == 201
    invitation = created.json()
    assert invitation["group_id"] == group_id
    assert invitation["invited_by"] > 0
    assert invitation["inviter_name"] == "alice"
    assert invitation["group_name"] == "Invitation test group"
    assert invitation["status"] == "pending"

    inbox = auth_client_user2.get("/groups/invitations")
    assert inbox.status_code == 200
    assert [item["id"] for item in inbox.json()] == [invitation["id"]]
    assert inbox.json()[0]["inviter_name"] == "alice"
    assert inbox.json()[0]["group_name"] == "Invitation test group"


def test_only_group_owner_can_send_in_app_invitation(
    auth_client_user1, auth_client_user2, user2
):
    group_id = _create_group(auth_client_user1)

    response = _send_invitation(auth_client_user2, group_id, user2.email)

    assert response.status_code == 403
    assert response.json()["detail"] == "Only owners can send invitations"


def test_invitation_rejects_unknown_user(auth_client_user1):
    group_id = _create_group(auth_client_user1)

    response = _send_invitation(
        auth_client_user1, group_id, "not-registered@example.com"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "User not found"


def test_duplicate_pending_invitation_is_conflict(
    auth_client_user1, user2
):
    group_id = _create_group(auth_client_user1)

    first = _send_invitation(auth_client_user1, group_id, user2.email)
    second = _send_invitation(auth_client_user1, group_id, user2.email)

    assert first.status_code == 201
    assert second.status_code == 409
    assert "already pending" in second.json()["detail"]


def test_recipient_acceptance_creates_membership_and_updates_invitation(
    auth_client_user1, auth_client_user2, user2, db
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)
    invitation_id = created.json()["id"]

    response = auth_client_user2.patch(
        f"/groups/invitations/{invitation_id}/respond",
        json={"status": "accepted"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert response.json()["responded_at"] is not None

    membership = (
        db.query(models.Members)
        .filter_by(group_id=group_id, user_id=user2.id)
        .first()
    )
    assert membership is not None
    assert membership.role == models.Role.member


def test_recipient_rejection_updates_invitation_without_membership(
    auth_client_user1, auth_client_user2, user2, db
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)
    invitation_id = created.json()["id"]

    response = auth_client_user2.patch(
        f"/groups/invitations/{invitation_id}/respond",
        json={"status": "rejected"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["responded_at"] is not None
    assert (
        db.query(models.Members)
        .filter_by(group_id=group_id, user_id=user2.id)
        .first()
        is None
    )


def test_invitation_cannot_be_responded_to_by_another_user(
    auth_client_user1, auth_client_user2, auth_client_user3, user2
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)

    response = auth_client_user3.patch(
        f"/groups/invitations/{created.json()['id']}/respond",
        json={"status": "accepted"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Invitation not found"


def test_invitation_cannot_be_responded_to_twice(
    auth_client_user1, auth_client_user2, user2
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)
    invitation_id = created.json()["id"]

    first = auth_client_user2.patch(
        f"/groups/invitations/{invitation_id}/respond",
        json={"status": "rejected"},
    )
    second = auth_client_user2.patch(
        f"/groups/invitations/{invitation_id}/respond",
        json={"status": "accepted"},
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["detail"] == "Invitation is no longer pending"


def test_response_rejects_invalid_status(
    auth_client_user1, auth_client_user2, user2
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(auth_client_user1, group_id, user2.email)

    response = auth_client_user2.patch(
        f"/groups/invitations/{created.json()['id']}/respond",
        json={"status": "maybe"},
    )

    assert response.status_code == 422


def test_admin_invitation_preserves_role_after_acceptance(
    auth_client_user1, auth_client_user2, user2, db
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(
        auth_client_user1, group_id, user2.email, role="admin"
    )

    assert created.status_code == 201
    assert created.json()["role"] == "admin"

    invitation_id = created.json()["id"]
    accepted = auth_client_user2.patch(
        f"/groups/invitations/{invitation_id}/respond",
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["role"] == "admin"

    membership = (
        db.query(models.Members)
        .filter_by(group_id=group_id, user_id=user2.id)
        .first()
    )
    assert membership is not None
    assert membership.role == models.Role.admin


def test_invitation_cannot_assign_owner_role(auth_client_user1, user2):
    group_id = _create_group(auth_client_user1)
    response = _send_invitation(
        auth_client_user1, group_id, user2.email, role="owner"
    )
    assert response.status_code == 422



def test_group_rejects_second_admin_invitation_after_admin_is_accepted(
    auth_client_user1, auth_client_user2, auth_client_user3, user2, user3
):
    group_id = _create_group(auth_client_user1)
    first = _send_invitation(
        auth_client_user1, group_id, user2.email, role="admin"
    )
    assert first.status_code == 201

    accepted = auth_client_user2.patch(
        f"/groups/invitations/{first.json()['id']}/respond",
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200

    second = _send_invitation(
        auth_client_user1, group_id, user3.email, role="admin"
    )
    assert second.status_code == 409
    assert "already has an admin" in second.json()["detail"]


def test_admin_invitation_acceptance_rechecks_existing_admin(
    auth_client_user1, auth_client_user2, user2, user3, db
):
    group_id = _create_group(auth_client_user1)
    created = _send_invitation(
        auth_client_user1, group_id, user2.email, role="admin"
    )
    assert created.status_code == 201

    # Simulate an Admin being assigned after this invitation was sent.
    db.add(
        models.Members(
            group_id=group_id,
            user_id=user3.id,
            role=models.Role.admin,
        )
    )
    db.commit()

    accepted = auth_client_user2.patch(
        f"/groups/invitations/{created.json()['id']}/respond",
        json={"status": "accepted"},
    )
    assert accepted.status_code == 409
    assert accepted.json()["detail"] == "Group already has an admin"

    membership = (
        db.query(models.Members)
        .filter_by(group_id=group_id, user_id=user2.id)
        .first()
    )
    assert membership is None
