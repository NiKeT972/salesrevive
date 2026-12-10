"""Interactive API for the synthetic dealer recovery workflow."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..config import get_settings
from ..db.models import RecoveryCase, RecoveryOutboxMessage
from ..db.session import session_scope
from ..recovery_detection import Detection, data_bounds, detect
from ..recovery_workflow import (
    CaseDetails, Followup, OpenCase, OutboxItem, RecoveryConflict, RecoveryNotFound, ReviewDecision,
    case_key, decide_review, open_case, record_followup,
)


def require_demo() -> None:
    if get_settings().app_mode != "demo":
        raise HTTPException(404, "The synthetic recovery workflow is available in demo mode.")


router = APIRouter(prefix="/api/recovery", tags=["dealer recovery"], dependencies=[Depends(require_demo)])


@contextmanager
def recovery_session():
    try:
        with session_scope() as session:
            yield session
    except RecoveryNotFound as error:
        raise HTTPException(404, str(error)) from error
    except RecoveryConflict as error:
        raise HTTPException(409, str(error)) from error
    except StaleDataError as error:
        raise HTTPException(409, "The case changed. Reload it and retry.") from error


def analysis_date(requested: date | None) -> date:
    first, last = data_bounds()
    chosen = requested or last
    if not first <= chosen <= last:
        raise HTTPException(422, f"The analysis date must be between {first} and {last}.")
    return chosen


def require_case(session: Session, case_id: str) -> RecoveryCase:
    case = session.get(RecoveryCase, case_id)
    if case is None:
        raise RecoveryNotFound("Recovery case not found.")
    return case


@router.get("/detections")
def detections(as_of: date | None = None, dealer_id: str | None = None,
               include_unflagged: bool = False, include_watchlist: bool = False) -> list[Detection]:
    """Flagged dealers ranked by priority (revenue at risk x recovery likelihood).

    include_watchlist adds weaker, uncorroborated declines; include_unflagged returns every dealer.
    A dealer filter always returns that dealer's comparison.
    """
    with recovery_session() as session:
        items = detect(session, analysis_date(as_of), dealer_id)
        if dealer_id is not None and not items:
            raise RecoveryNotFound("Dealer not found.")
        if include_unflagged or dealer_id is not None:
            return items
        return [item for item in items if item.flagged or (include_watchlist and item.watchlist)]


@router.get("/cases")
def cases(limit: Annotated[int, Query(ge=1, le=300)] = 100,
          offset: Annotated[int, Query(ge=0)] = 0) -> list[CaseDetails]:
    """List persisted recovery cases in snapshot order."""
    with recovery_session() as session:
        rows = session.scalars(select(RecoveryCase).order_by(RecoveryCase.opened_on.desc(), RecoveryCase.case_id)
                               .offset(offset).limit(limit))
        return [CaseDetails.model_validate(row) for row in rows]


@router.post("/cases")
def create_case(request: OpenCase) -> CaseDetails:
    """Create or retrieve a case and prepare a draft for explicit review."""
    as_of = analysis_date(request.as_of)
    try:
        with recovery_session() as session:
            return CaseDetails.model_validate(open_case(session, request.dealer_id, as_of))
    except IntegrityError:
        # Two concurrent opens can observe the same absent case before one inserts it.
        with recovery_session() as session:
            existing = session.get(RecoveryCase, case_key(request.dealer_id, as_of))
            if existing is not None:
                return CaseDetails.model_validate(existing)
        raise


@router.get("/cases/{case_id}")
def case_details(case_id: str) -> CaseDetails:
    """Inspect the draft, evidence, owner and event history for a case."""
    with recovery_session() as session:
        return CaseDetails.model_validate(require_case(session, case_id))


@router.post("/cases/{case_id}/review")
def review_case(case_id: str, request: ReviewDecision) -> CaseDetails:
    """Approve or reject the exact reviewed revision. Approval queues simulated messages."""
    with recovery_session() as session:
        case = require_case(session, case_id)
        decide_review(session, case, request)
        return CaseDetails.model_validate(case)


@router.post("/cases/{case_id}/followup")
def followup_case(case_id: str, request: Followup) -> CaseDetails:
    """Advance the demo clock or record a follow-up outcome."""
    with recovery_session() as session:
        case = require_case(session, case_id)
        record_followup(session, case, request)
        return CaseDetails.model_validate(case)


@router.get("/outbox")
def outbox(case_id: str | None = None, limit: Annotated[int, Query(ge=1, le=600)] = 100,
           offset: Annotated[int, Query(ge=0)] = 0) -> list[OutboxItem]:
    """List captured messages. Every entry represents simulated delivery."""
    with recovery_session() as session:
        query = select(RecoveryOutboxMessage)
        if case_id is not None:
            query = query.where(RecoveryOutboxMessage.case_id == case_id)
        rows = session.scalars(query.order_by(RecoveryOutboxMessage.queued_on.desc(),
                                              RecoveryOutboxMessage.case_id, RecoveryOutboxMessage.channel)
                               .offset(offset).limit(limit))
        return [OutboxItem.model_validate(row) for row in rows]
