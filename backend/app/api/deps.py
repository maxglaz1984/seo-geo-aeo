"""Общие зависимости API: доступ к проекту с проверкой прав."""
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Project, Role, User
from app.security import get_current_user


def get_project(project_id: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> Project:
    project = db.get(Project, project_id)
    if project is None or not project.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Проект не найден")
    # Администратор видит все проекты; остальные — только свои
    if user.role != Role.admin and project.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к проекту")
    return project
