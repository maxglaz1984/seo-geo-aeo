"""Ресурсы рекомендаций."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_project
from app.database import get_db
from app.models import Project, RecStatus, Recommendation, Role, User
from app.schemas import RecommendationOut, RecommendationPatch
from app.security import get_current_user, require_writer

router = APIRouter(tags=["recommendations"])


@router.get("/projects/{project_id}/recommendations", response_model=list[RecommendationOut])
def list_recommendations(project: Project = Depends(get_project), db: Session = Depends(get_db),
                         status_filter: str | None = Query(default=None, alias="status"),
                         group: str | None = None):
    q = select(Recommendation).where(Recommendation.project_id == project.id)
    if status_filter:
        q = q.where(Recommendation.status == RecStatus(status_filter))
    if group:
        q = q.where(Recommendation.group == group)
    return db.scalars(q.order_by(Recommendation.priority.desc())).all()


@router.patch("/recommendations/{rec_id}", response_model=RecommendationOut)
def patch_recommendation(rec_id: int, body: RecommendationPatch,
                         db: Session = Depends(get_db), user: User = Depends(require_writer)):
    rec = db.get(Recommendation, rec_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рекомендация не найдена")
    project = db.get(Project, rec.project_id)
    if user.role != Role.admin and project.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к проекту")
    rec.status = RecStatus(body.status)
    db.commit()
    db.refresh(rec)
    return rec
