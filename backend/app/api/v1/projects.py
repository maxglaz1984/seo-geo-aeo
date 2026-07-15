"""Ресурсы /projects: проекты, ключевые фразы, источники, внеплановый сбор."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_project
from app.connectors.registry import DEFAULT_ENABLED, SOURCE_META
from app.database import get_db
from app.kpi.catalog import KPI_BY_CODE
from app.kpi.normalize import effective_range
from app.kpi.quality import InvariantViolation, check_weights
from app.models import Keyword, Notification, Project, ProjectSource, User
from app.schemas import (
    KeywordBulkIn,
    KeywordList,
    KeywordOut,
    NotificationOut,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    SourceOut,
    SourcePatch,
)
from app.security import get_current_user, require_writer

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(Project).where(Project.is_active.is_(True))
    if user.role.value != "admin":
        q = q.where(Project.owner_id == user.id)
    return db.scalars(q.order_by(Project.id)).all()


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, db: Session = Depends(get_db),
                   user: User = Depends(require_writer)):
    project = Project(**body.model_dump(), owner_id=user.id)
    db.add(project)
    db.flush()
    # Конфигурация источников по умолчанию (GA4 — отключён, раздел 1.2.2 ВКР)
    for meta in SOURCE_META:
        db.add(ProjectSource(project_id=project.id, code=meta["code"],
                             enabled=meta["code"] in DEFAULT_ENABLED))
    db.commit()
    db.refresh(project)
    return project


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(body: ProjectUpdate, project: Project = Depends(get_project),
                   db: Session = Depends(get_db), _: User = Depends(require_writer)):
    updates = body.model_dump(exclude_unset=True)
    # Инварианты конфигурации проверяются тем же кодом, что и в расчётном ядре
    # (раздел 2.2.1), чтобы некорректная настройка отвергалась на границе системы,
    # а не приводила к остановке еженедельного цикла
    try:
        if "vvi_weights" in updates:
            check_weights(updates["vvi_weights"])
        for code, bounds in (updates.get("kpi_ranges") or {}).items():
            kpi = KPI_BY_CODE.get(code)
            if kpi is None:
                raise InvariantViolation(f"Неизвестный показатель «{code}»")
            effective_range(kpi, {code: bounds})
    except InvariantViolation as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    for field, value in updates.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project: Project = Depends(get_project), db: Session = Depends(get_db),
                   _: User = Depends(require_writer)):
    project.is_active = False  # мягкое удаление: история наблюдений сохраняется
    db.commit()


# --- ключевые фразы ---------------------------------------------------------
@router.get("/{project_id}/keywords", response_model=KeywordList)
def list_keywords(project: Project = Depends(get_project), db: Session = Depends(get_db),
                  limit: int = 100, offset: int = 0):
    total = db.scalar(select(func.count()).select_from(Keyword)
                      .where(Keyword.project_id == project.id))
    items = db.scalars(select(Keyword).where(Keyword.project_id == project.id)
                       .order_by(Keyword.priority, Keyword.id).limit(limit).offset(offset)).all()
    return KeywordList(items=[KeywordOut.model_validate(k) for k in items], total=total)


@router.post("/{project_id}/keywords", response_model=KeywordList, status_code=status.HTTP_201_CREATED)
def add_keywords(body: KeywordBulkIn, project: Project = Depends(get_project),
                 db: Session = Depends(get_db), _: User = Depends(require_writer)):
    existing = set(db.scalars(select(Keyword.phrase).where(Keyword.project_id == project.id)))
    created = []
    for item in body.items:
        if item.phrase in existing:
            continue
        kw = Keyword(project_id=project.id, **item.model_dump())
        db.add(kw)
        created.append(kw)
    db.commit()
    return KeywordList(items=[KeywordOut.model_validate(k) for k in created], total=len(created))


@router.delete("/{project_id}/keywords/{keyword_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_keyword(keyword_id: int, project: Project = Depends(get_project),
                   db: Session = Depends(get_db), _: User = Depends(require_writer)):
    kw = db.get(Keyword, keyword_id)
    if kw is None or kw.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фраза не найдена")
    db.delete(kw)
    db.commit()


# --- источники данных --------------------------------------------------------
@router.get("/{project_id}/sources", response_model=list[SourceOut])
def list_sources(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    states = {s.code: s.enabled for s in db.scalars(
        select(ProjectSource).where(ProjectSource.project_id == project.id))}
    return [SourceOut(code=m["code"], name=m["name"], optional=m["optional"],
                      warning=m["warning"],
                      enabled=states.get(m["code"], m["code"] in DEFAULT_ENABLED))
            for m in SOURCE_META]


@router.patch("/{project_id}/sources/{code}", response_model=SourceOut)
def toggle_source(code: str, body: SourcePatch, project: Project = Depends(get_project),
                  db: Session = Depends(get_db), _: User = Depends(require_writer)):
    meta = next((m for m in SOURCE_META if m["code"] == code), None)
    if meta is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Неизвестный источник")
    source = db.scalar(select(ProjectSource).where(
        ProjectSource.project_id == project.id, ProjectSource.code == code))
    if source is None:
        source = ProjectSource(project_id=project.id, code=code)
        db.add(source)
    source.enabled = body.enabled
    db.commit()
    return SourceOut(code=code, name=meta["name"], optional=meta["optional"],
                     warning=meta["warning"], enabled=source.enabled)


# --- уведомления и внеплановый сбор -------------------------------------------
@router.get("/{project_id}/notifications", response_model=list[NotificationOut])
def list_notifications(project: Project = Depends(get_project), db: Session = Depends(get_db),
                       limit: int = 20):
    return db.scalars(select(Notification).where(Notification.project_id == project.id)
                      .order_by(Notification.created_at.desc()).limit(limit)).all()


@router.post("/{project_id}/collect")
def trigger_collect(project: Project = Depends(get_project), _: User = Depends(require_writer)):
    """Внеплановый сбор данных по запросу пользователя (ФТ-3)."""
    from app.tasks.collect import collect_project

    result = collect_project.delay(project.id)
    return {"task_id": result.id}
