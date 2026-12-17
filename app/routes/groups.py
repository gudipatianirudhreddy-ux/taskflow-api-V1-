from fastapi import APIRouter, Depends, HTTPException, logger, status, Request
from fastapi.responses import HTMLResponse
from .. import database,models,schemas
from sqlalchemy.orm import Session
from typing import List
from ..auth import get_current_user
import secrets
from html import escape
import os
from datetime import timedelta, datetime,timezone
from app.services.email_service import send_group_invitation
from app.models import InvitationStatus,Role
from app.services import group_invitation_service
from app.date_utils import normalize_due_date_input
router=APIRouter(
    prefix='/groups',
    tags=['Groups']
)

@router.post('/',status_code=status.HTTP_201_CREATED,response_model=schemas.GroupPost)
def create_group(posts: schemas.Group,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    added=models.Groups(**posts.dict(), owners_id=current_user["id"])
    db.add(added)
    db.commit()
    db.refresh(added)
    owner_member=models.Members(group_id=added.id,user_id=current_user["id"],role="owner")
    db.add(owner_member)
    db.commit()
    return added

@router.get('/',status_code=status.HTTP_200_OK, response_model=List[schemas.GroupPost])
def get_groups(db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    getting=db.query(models.Groups).join(models.Members,models.Groups.id==models.Members.group_id).filter(models.Members.user_id==current_user["id"]).all()

    return getting

@router.get("/invitations",response_model=list[schemas.InGroupInvitationResponse])
def get_invitations(db: Session=Depends(database.get_db), current_user=Depends(get_current_user)):
    invitations=group_invitation_service.user_invitation(db=db,current_user_id=current_user["id"])
    return invitations

@router.get("/{group_id}",status_code=status.HTTP_200_OK, response_model=schemas.GroupPost)
def getting_post(group_id: int, db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    post=db.query(models.Groups).join(models.Members,models.Groups.id==models.Members.group_id).filter(models.Members.user_id==current_user["id"],models.Groups.id==group_id).first()
    if not post:
         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not there or not authorized")
    return post

@router.patch("/{group_id}",status_code=status.HTTP_302_FOUND, response_model=schemas.GroupPost)
def updated_group(group_id: int,posts: schemas.UpdateGroup,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    up=db.query(models.Groups).filter(models.Groups.id==group_id, models.Groups.owners_id==current_user["id"])
    updates=posts.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
              status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update"
        )
    if not up.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found or group not found")
    up.update(updates, synchronize_session=False)
    db.commit()
    return up.first()

@router.delete("/{group_id}", status_code=status.HTTP_202_ACCEPTED,)
def delete(group_id: int, db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
     group=db.query(models.Groups).filter(models.Groups.id==group_id, models.Groups.owners_id==current_user["id"])
     if not group.first():
         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found or group not found")
     try:
         db.query(models.InGroupInvitation).filter(models.InGroupInvitation.group_id==group_id).delete(synchronize_session=False)
         db.delete(group.first())
         db.commit()
     except Exception as e:
         db.rollback()
         logger.error(f"GROUP DELETE ERROR: {repr(e)}")
         raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error deleting group")
     return {"message":"Group deleted successfully"}

@router.post("/{group_id}/invite", status_code=status.HTTP_201_CREATED,response_model=schemas.InGroupInvitationResponse)
def send_invite(invite: schemas.GroupInvitationBase,group_id: int,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    invitation=group_invitation_service.in_group_invitation(db=db,invitation_data=invite,group_id=group_id,current_user_id=current_user["id"])
    return invitation
    
@router.patch("/invitations/{invitation_id}/respond",response_model=schemas.InGroupInvitationResponse)
def respond_to_invitation(invitation_id: int,response:schemas.GroupInvitationRespond ,db: Session=Depends(database.get_db),current_user= Depends(get_current_user)):
    inv=group_invitation_service.respond_to_invitation(db=db,
                                                        current_user_id=current_user["id"],
                                                        invitation_id=invitation_id,
                                                        response=response.status)
    return inv
    


@router.get("/{group_id}/members", status_code=status.HTTP_200_OK, response_model=List[schemas.GroupMemberResponse])
def get_group_members(group_id: int, db: Session = Depends(database.get_db), current_user=Depends(get_current_user)):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group does not exist")

    is_member = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == current_user["id"]
    ).first()
    if not is_member:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not a member of this group")

    members = db.query(
        models.Users.id,
        models.Users.username,
        models.Users.email,
        models.Members.role,
        models.Members.joined_at
    ).join(
        models.Members, models.Users.id == models.Members.user_id
    ).filter(
        models.Members.group_id == group_id
    ).all()

    return members


@router.post("/{group_id}/leave", status_code=status.HTTP_200_OK, response_model=schemas.MessageResponse)
def leave_group(group_id: int, db: Session = Depends(database.get_db), current_user=Depends(get_current_user)):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group does not exist")

    member = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == current_user["id"]
    ).first()
    if not member:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are not a member of this group")

    if member.role == Role.owner:
        owner_count = db.query(models.Members).filter(
            models.Members.group_id == group_id,
            models.Members.role == Role.owner
        ).count()
        if owner_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Group owner cannot leave the group if they are the only owner"
            )

    db.delete(member)
    db.commit()
    return {"message": "Successfully left the group"}


@router.delete("/{group_id}/members/{user_id}", status_code=status.HTTP_200_OK, response_model=schemas.MessageResponse)
def remove_group_member(group_id: int, user_id: int, db: Session = Depends(database.get_db), current_user=Depends(get_current_user)):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group does not exist")

    current_member = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == current_user["id"]
    ).first()
    if not current_member or current_member.role != Role.owner:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the group owner can remove members")

    target_member = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == user_id
    ).first()
    if not target_member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user is not a member of this group")

    if target_member.role == Role.owner:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove group owner")

    db.delete(target_member)
    db.commit()
    return {"message": "Member removed successfully"}



def _get_group_member_or_403(group_id: int, db: Session, user_id: int):
    member = db.query(models.Members).filter(
        models.Members.group_id == group_id,
        models.Members.user_id == user_id,
    ).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group",
        )
    return member


def _get_group_task_or_404(group_id: int, task_id: int, db: Session):
    task = db.query(models.GroupTask).filter(
        models.GroupTask.id == task_id,
        models.GroupTask.group_id == group_id,
    ).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found in this group",
        )
    return task


def _is_task_assignee(task_id: int, user_id: int, db: Session) -> bool:
    return db.query(models.GroupTaskAssignment.id).filter(
        models.GroupTaskAssignment.task_id == task_id,
        models.GroupTaskAssignment.user_id == user_id,
    ).first() is not None


def _can_manage_group_task(group, member, user_id: int, task_id: int, db: Session) -> bool:
    return (
        group.owners_id == user_id
        or member.role == models.Role.admin
        or _is_task_assignee(task_id, user_id, db)
    )


@router.post(
    "/{group_id}/tasks",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.GroupTaskResponse,
)
def make_tasks(
    group_id: int,
    posts: schemas.GroupTasksCreate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    if group.owners_id != current_user["id"] and member.role != models.Role.admin:
        raise HTTPException(
            status_code=403,
            detail="Only the group owner or admin can create tasks.",
        )

    requested_ids = set(posts.assignee_ids)
    valid_ids = {
        row[0]
        for row in db.query(models.Members.user_id).filter(
            models.Members.group_id == group_id,
            models.Members.user_id.in_(requested_ids),
        ).all()
    }
    if valid_ids != requested_ids:
        raise HTTPException(
            status_code=400,
            detail="One or more assignee IDs are not valid members of the group",
        )

    task_data = posts.model_dump(exclude={"assignee_ids"}, exclude_none=True)
    # if "due_date" in task_data:
    #     task_data["due_date"] = normalize_due_date_input(task_data["due_date"])

    task = models.GroupTask(
        **task_data,
        group_id=group_id,
        created_by=current_user["id"],
        completed=False,
    )
    try:
        db.add(task)
        db.flush()
        db.add_all([
            models.GroupTaskAssignment(
                task_id=task.id,
                user_id=user_id,
                completed=False,
            )
            for user_id in posts.assignee_ids
        ])
        db.commit()
        db.refresh(task)
        return task
    except Exception:
        db.rollback()
        raise


@router.get(
    "/{group_id}/tasks",
    status_code=status.HTTP_200_OK,
    response_model=List[schemas.GroupTaskResponse],
)
def get_group_tasks(
    group_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    query = db.query(models.GroupTask).filter(models.GroupTask.group_id == group_id)

    is_owner_or_admin = (
        group.owners_id == current_user["id"]
        or member.role == models.Role.admin
    )
    if not is_owner_or_admin:
        query = query.filter(
            models.GroupTask.assignments.any(
                models.GroupTaskAssignment.user_id == current_user["id"]
            )
        )
    return query.order_by(models.GroupTask.id.desc()).all()


@router.get(
    "/{group_id}/tasks/{task_id}",
    status_code=status.HTTP_200_OK,
    response_model=schemas.GroupTaskResponse,
)
def get_group_task(
    group_id: int,
    task_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    task = _get_group_task_or_404(group_id, task_id, db)

    is_owner_or_admin = (
        group.owners_id == current_user["id"]
        or member.role == models.Role.admin
    )
    if not is_owner_or_admin and not _is_task_assignee(task_id, current_user["id"], db):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to view this task",
        )
    return task


@router.patch(
    "/{group_id}/tasks/{task_id}",
    status_code=status.HTTP_200_OK,
    response_model=schemas.GroupTaskResponse,
)
def update_group_task(
    group_id: int,
    task_id: int,
    task_update: schemas.GroupTaskUpdate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    task = _get_group_task_or_404(group_id, task_id, db)

    if group.owners_id != current_user["id"] and member.role != models.Role.admin:
        raise HTTPException(
            status_code=403,
            detail="Only the group owner or admin can update task details and assignments",
        )

    update_data = task_update.model_dump(exclude_unset=True)
    # if "due_date" in update_data:
    #     update_data["due_date"] = normalize_due_date_input(update_data["due_date"])
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    new_assignee_ids = update_data.pop("assignee_ids", None)
    try:
        for field, value in update_data.items():
            setattr(task, field, value)

        if new_assignee_ids is not None:
            requested_ids = set(new_assignee_ids)
            valid_ids = {
                row[0]
                for row in db.query(models.Members.user_id).filter(
                    models.Members.group_id == group_id,
                    models.Members.user_id.in_(requested_ids),
                ).all()
            }
            if valid_ids != requested_ids:
                raise HTTPException(
                    status_code=400,
                    detail="One or more assignee IDs are not valid members of the group",
                )

            existing_assignments = db.query(models.GroupTaskAssignment).filter(
                models.GroupTaskAssignment.task_id == task_id
            ).all()
            existing_by_user_id = {
                assignment.user_id: assignment
                for assignment in existing_assignments
            }
            existing_ids = set(existing_by_user_id)
            removed_ids = existing_ids - requested_ids
            added_ids = requested_ids - existing_ids

            for user_id in removed_ids:
                db.delete(existing_by_user_id[user_id])

            new_assignments = [
                models.GroupTaskAssignment(
                    task_id=task_id,
                    user_id=user_id,
                    completed=False,
                )
                for user_id in added_ids
            ]
            db.add_all(new_assignments)

            completion_states = [
                existing_by_user_id[user_id].completed
                if user_id in existing_by_user_id
                else False
                for user_id in requested_ids
            ]
            task.completed = bool(completion_states) and all(completion_states)

        db.commit()
        db.refresh(task)
        return task
    except Exception:
        db.rollback()
        raise


@router.patch(
    "/{group_id}/tasks/{task_id}/my-assignment",
    status_code=status.HTTP_200_OK,
    response_model=schemas.GroupTaskResponse,
)
def update_my_group_task_assignment(
    group_id: int,
    task_id: int,
    assignment_update: schemas.GroupTaskAssignmentUpdate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    _get_group_member_or_403(group_id, db, current_user["id"])
    task = _get_group_task_or_404(group_id, task_id, db)

    assignment = db.query(models.GroupTaskAssignment).filter(
        models.GroupTaskAssignment.task_id == task_id,
        models.GroupTaskAssignment.user_id == current_user["id"],
    ).first()
    if not assignment:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this task",
        )

    assignment.completed = assignment_update.completed
    all_assignments = db.query(models.GroupTaskAssignment).filter(
        models.GroupTaskAssignment.task_id == task_id
    ).all()
    task.completed = bool(all_assignments) and all(
        item.completed for item in all_assignments
    )

    db.commit()
    db.refresh(task)
    return task


@router.delete(
    "/{group_id}/tasks/{task_id}",
    status_code=status.HTTP_200_OK,
    response_model=schemas.MessageResponse,
)
def delete_group_task(
    group_id: int,
    task_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    _get_group_member_or_403(group_id, db, current_user["id"])
    task = _get_group_task_or_404(group_id, task_id, db)

    if group.owners_id != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="Only the group owner can delete tasks",
        )

    db.delete(task)
    db.commit()
    return {"message": "Task deleted successfully"}


@router.get(
    "/{group_id}/my-tasks",
    status_code=status.HTTP_200_OK,
    response_model=List[schemas.GroupTaskResponse],
)
def get_my_tasks(
    group_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    _get_group_member_or_403(group_id, db, current_user["id"])
    return (
        db.query(models.GroupTask)
        .filter(
            models.GroupTask.group_id == group_id,
            models.GroupTask.assignments.any(
                models.GroupTaskAssignment.user_id == current_user["id"]
            ),
        )
        .order_by(models.GroupTask.id.desc())
        .all()
    )


@router.post(
    "/{group_id}/tasks/{task_id}/subtasks",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.GroupSubtaskResponse,
)
def create_group_subtask(
    group_id: int,
    task_id: int,
    subtask: schemas.GroupSubtaskCreate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    _get_group_task_or_404(group_id, task_id, db)
    if not _can_manage_group_task(group, member, current_user["id"], task_id, db):
        raise HTTPException(status_code=403, detail="You are not authorized to add subtasks to this task")

    subtask_data = subtask.model_dump(exclude_unset=True, exclude={"group_task_id"})
    # if "due_date" in subtask_data:
    #     subtask_data["due_date"] = normalize_due_date_input(subtask_data["due_date"])
    new_subtask = models.GroupSubtask(**subtask_data, group_task_id=task_id)
    db.add(new_subtask)
    db.commit()
    db.refresh(new_subtask)
    return new_subtask


@router.get(
    "/{group_id}/tasks/{task_id}/subtasks",
    status_code=status.HTTP_200_OK,
    response_model=List[schemas.GroupSubtaskResponse],
)
def get_group_subtasks(
    group_id: int,
    task_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    _get_group_task_or_404(group_id, task_id, db)
    if not _can_manage_group_task(group, member, current_user["id"], task_id, db):
        raise HTTPException(status_code=403, detail="You are not authorized to view subtasks for this task")

    return db.query(models.GroupSubtask).filter(
        models.GroupSubtask.group_task_id == task_id
    ).order_by(models.GroupSubtask.id).all()


@router.patch(
    "/{group_id}/tasks/subtasks/{subtask_id}",
    status_code=status.HTTP_200_OK,
    response_model=schemas.GroupSubtaskResponse,
)
def update_group_subtask(
    group_id: int,
    subtask_id: int,
    subtask_update: schemas.GroupSubtaskUpdate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    subtask = (
        db.query(models.GroupSubtask)
        .join(models.GroupTask, models.GroupSubtask.group_task_id == models.GroupTask.id)
        .filter(
            models.GroupSubtask.id == subtask_id,
            models.GroupTask.group_id == group_id,
        )
        .first()
    )
    if not subtask:
        raise HTTPException(status_code=404, detail="Subtask not found in this group")

    task = _get_group_task_or_404(group_id, subtask.group_task_id, db)
    if not _can_manage_group_task(group, member, current_user["id"], task.id, db):
        raise HTTPException(status_code=403, detail="You are not authorized to update this subtask")

    update_data = subtask_update.model_dump(exclude_unset=True)
    # if "due_date" in update_data:
    #     update_data["due_date"] = normalize_due_date_input(update_data["due_date"])
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    for field, value in update_data.items():
        setattr(subtask, field, value)

    db.commit()
    db.refresh(subtask)
    return subtask


@router.delete(
    "/{group_id}/tasks/subtasks/{subtask_id}",
    status_code=status.HTTP_200_OK,
    response_model=schemas.MessageResponse,
)
def delete_group_subtask(
    group_id: int,
    subtask_id: int,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user),
):
    group = db.query(models.Groups).filter(models.Groups.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member = _get_group_member_or_403(group_id, db, current_user["id"])
    subtask = (
        db.query(models.GroupSubtask)
        .join(models.GroupTask, models.GroupSubtask.group_task_id == models.GroupTask.id)
        .filter(
            models.GroupSubtask.id == subtask_id,
            models.GroupTask.group_id == group_id,
        )
        .first()
    )
    if not subtask:
        raise HTTPException(status_code=404, detail="Subtask not found in this group")

    task = _get_group_task_or_404(group_id, subtask.group_task_id, db)
    if not _can_manage_group_task(group, member, current_user["id"], task.id, db):
        raise HTTPException(status_code=403, detail="You are not authorized to delete this subtask")

    db.delete(subtask)
    db.commit()
    return {"message": "Subtask deleted successfully"}

@router.patch("/{group_id}/members/{user_id}/role",status_code=status.HTTP_200_OK,response_model=schemas.GroupMemberResponse)
def update_group_member_role(
    group_id: int,
    user_id: int,
    role_update: schemas.RoleMemberUpdate,
    db: Session = Depends(database.get_db),
    current_user=Depends(get_current_user)):
    group=db.query(models.Groups).filter(models.Groups.id==group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group.owners_id!=current_user["id"]:
        raise HTTPException(status_code=403, detail="You are not authorized to update this member's role")
    target_member=db.query(models.Members).filter(models.Members.group_id==group_id, models.Members.user_id==user_id).first()
    if not target_member:
        raise HTTPException(status_code=404, detail="Member not found in this group")
    new_role=models.Role(role_update.role)
    if new_role==models.Role.admin:
        existing_admin=db.query(models.Members).filter(models.Members.group_id==group_id, models.Members.role==models.Role.admin,models.Members.user_id!=user_id).first()
        if existing_admin:
            raise HTTPException(status_code=400, detail="Group already has an admin")
        target_member.role=new_role
        try:
            db.commit()
            db.refresh(target_member)
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=500, detail="Failed to update member role")
        member=db.query(models.Users.id,models.Users.username,models.Users.email,models.Members.role).join(models.Members,models.Members.user_id==models.Users.id).filter(models.Members.group_id==group_id,models.Members.user_id==user_id).first()
        return schemas.GroupMemberResponse(
            id=member.id,
            username=member.username,
            email=member.email,
            role=member.role
        )
    

    

   

