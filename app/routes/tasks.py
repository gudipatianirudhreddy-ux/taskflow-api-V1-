from fastapi import APIRouter, Depends, HTTPException,status
from .. import database,models,schemas
from sqlalchemy.orm import Session
from typing import List
from ..auth import get_current_user
from app.date_utils import normalize_due_date_input
router=APIRouter(
    prefix="/tasks",
    tags=['Posts']
)

@router.get("/",status_code=status.HTTP_200_OK,response_model=List[schemas.TasksPost])
def get_tasks(current_user= Depends(get_current_user),db: Session = Depends(database.get_db)):
    tasks=db.query(models.tasks).filter(models.tasks.users_id==current_user["id"]).all()
    return tasks

@router.post("/",status_code=status.HTTP_200_OK,response_model=schemas.TasksPost)
def post_tasks(posts: schemas.Tasks,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    task_data = posts.model_dump()
    # task_data["due_date"] = normalize_due_date_input(task_data.get("due_date"))
    added = models.tasks(**task_data, users_id=current_user["id"])
    db.add(added)
    db.commit()
    db.refresh(added)
    return added

@router.get("/{id}",status_code=status.HTTP_200_OK,response_model=schemas.TasksPost)
def getting_tasks(id: int, db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    ans=db.query(models.tasks).filter(models.tasks.id==id, models.tasks.users_id==current_user["id"]).first()
    if not ans:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Invalid id")
    return ans

@router.delete("/{id}", status_code=status.HTTP_201_CREATED)
def delete_tasks(id: int, db: Session = Depends(database.get_db),current_user= Depends(get_current_user) ):
    deli=db.query(models.tasks).filter(models.tasks.id==id,models.tasks.users_id==current_user["id"]).first()
    if not deli:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid id or id do not exist")
    db.delete(deli)
    db.commit()
    return {"Message":"Deleted successfully"}

@router.put("/{id}",status_code=status.HTTP_200_OK,response_model=schemas.TasksPost)
def update_tasks(id: int,posts: schemas.TaskUpdate,db: Session = Depends(database.get_db),current_user= Depends(get_current_user) ):
    qur=db.query(models.tasks).filter(models.tasks.id==id,models.tasks.users_id==current_user["id"])
    if not qur.first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="id do not exists or not found")
    update_data = posts.model_dump(exclude_unset=True)
    task=qur.first()
    # update_data["due_date"] = normalize_due_date_input(update_data.get("due_date"))
    for key,value in update_data.items():
        setattr(task,key,value)
    db.commit()
    db.refresh(task)
    return task
   

@router.post("/{task_id}/subtasks",status_code=status.HTTP_201_CREATED,response_model=schemas.SubtaskResponse)
def create_subtask(task_id: int, subtask:schemas.SubtaskCreate, db: Session=Depends(database.get_db),current_user=Depends(get_current_user)):
    task = db.query(models.tasks).filter(models.tasks.id==task_id, models.tasks.users_id==current_user["id"]).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found or you do not have permission to add subtasks.")
    
    subtask_data = subtask.model_dump()
    # subtask_data["due_date"] = normalize_due_date_input(subtask_data.get("due_date"))
    new_subtask = models.subtasks(**subtask_data, task_id=task_id)
    db.add(new_subtask)
    db.commit()
    db.refresh(new_subtask)
    return new_subtask

@router.get("/{task_id}/subtasks",status_code=status.HTTP_200_OK,response_model=List[schemas.SubtaskResponse])
def get_subtasks(task_id: int, db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    task = db.query(models.tasks).filter(
        models.tasks.id == task_id,
        models.tasks.users_id == current_user["id"]
    ).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found or you do not have permission to view subtasks."
        )

    sub = db.query(models.subtasks).filter(models.subtasks.task_id == task_id).all()
    return sub

@router.put("/subtasks/{subtask_id}",status_code=status.HTTP_200_OK,response_model=schemas.SubtaskResponse)
def update_subtask(subtask_id: int,subtask:schemas.SubtaskUpdate,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    sub = (
    db.query(models.subtasks)
    .join(
        models.tasks,
        models.subtasks.task_id == models.tasks.id
    )
    .filter(
        models.subtasks.id == subtask_id,
        models.tasks.users_id == current_user["id"]
    )
)
    subtask_obj = sub.first()
    if not subtask_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subtask not found or you do not have permission to update subtask.")
    update_data = subtask.model_dump(exclude_unset=True)
    # if "due_date" in update_data:
    #     update_data["due_date"] = normalize_due_date_input(update_data["due_date"])
    for key, value in update_data.items():
        setattr(subtask_obj, key, value)
    db.commit()
    db.refresh(subtask_obj)
    return subtask_obj

@router.delete("/subtasks/{subtask_id}",status_code=status.HTTP_200_OK)
def delete_subtask(subtask_id: int,db: Session = Depends(database.get_db),current_user= Depends(get_current_user)):
    sub = (
    db.query(models.subtasks)
    .join(
        models.tasks,
        models.subtasks.task_id == models.tasks.id
    )
    .filter(
        models.subtasks.id == subtask_id,
        models.tasks.users_id == current_user["id"]
    )
    )
    subtask_obj = sub.first()
    if not subtask_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subtask not found or you do not have permission to delete subtask.")
    db.delete(subtask_obj)
    db.commit()
    return {"Message":"Deleted successfully"}
