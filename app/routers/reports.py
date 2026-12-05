from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("", status_code=201)
def create_report(
    payload: schemas.ReportCreate,
    db: Session = Depends(get_db),
) -> schemas.ReportRead:
    return crud.create_report(db, payload)


@router.post("/{report_id}/submit")
def submit_report(
    report_id: int,
    db: Session = Depends(get_db),
) -> schemas.ReportRead:
    return crud.submit_report(db, report_id)