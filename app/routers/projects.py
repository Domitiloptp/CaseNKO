from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", status_code=201)
def create_project(
    payload: schemas.ProjectCreate,
    db: Session = Depends(get_db),
) -> schemas.ProjectCreated:
    return crud.create_project(db, payload)


@router.put("/{project_id}")
def update_project(
    project_id: int,
    payload: schemas.ProjectUpdate,
    db: Session = Depends(get_db),
) -> schemas.ProjectCreated:
    return crud.update_project(db, project_id, payload)


@router.post("/{project_id}/events", status_code=201)
def create_event(
    project_id: int,
    payload: schemas.EventCreate,
    db: Session = Depends(get_db),
) -> schemas.EventCreated:
    return crud.create_event(db, project_id, payload)


@router.post("/{project_id}/indicators", status_code=201)
def create_indicator(
    project_id: int,
    payload: schemas.IndicatorCreate,
    db: Session = Depends(get_db),
) -> schemas.IndicatorCreated:
    return crud.create_indicator(db, project_id, payload)