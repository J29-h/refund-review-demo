from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.domain.classification import normalize_code
from app.domain.policy import PRIORITY_CODE, REVIEW_DAYS, WEEKDAYS
from app.models import ApplicationState

router = APIRouter(prefix="/api/v1", tags=["system"])


WEEKDAY_NAMES = {v: k for k, v in WEEKDAYS.items()}


@router.get("/health")
def health():
    return {"status": "ok", "version": "2.0.0"}


@router.get("/ready")
def ready(request: Request):
    try:
        with request.app.state.sessions() as session:
            if session.scalar(select(ApplicationState.id).where(ApplicationState.id == 1)) != 1:
                raise HTTPException(503, detail={"code": "database_not_initialized"})
    except SQLAlchemyError:
        raise HTTPException(503, detail={"code": "database_unavailable"}) from None
    return {"status": "ready"}


@router.get("/capabilities")
def capabilities(request: Request):
    return {"languages": ["ar", "en"], "timezone": request.app.state.settings.timezone,
            "authentication_enabled": False, "manual_status_enabled": False,
            "upload_enabled": True, "export_enabled": True,
            "record_ages": ["NEW", "HISTORICAL"],
            "priority_code": normalize_code(PRIORITY_CODE), "review_days": [WEEKDAY_NAMES[d] for d in REVIEW_DAYS]}
