"""Orchestrate detection, engagement and management routing in the synthetic demo."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Literal

from typing_extensions import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from .config import get_settings
from .db.models import Dealer, Employee, RecoveryCase, RecoveryOutboxMessage
from .recovery_detection import Detection, detect
from .recovery_engagement import Draft, DraftReview, eligible_offers, prepare_review, review_is_current

Reviewer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
CaseStatus = Literal["open", "engaged", "escalated", "recovered"]
ReviewStatus = Literal["pending", "approved", "rejected"]
EventType = Literal["opened", "approved", "rejected", "clock_advanced", "unresolved", "escalated", "recovered"]


class RecoveryConflict(ValueError):
    """The requested transition cannot be applied to the current case."""


class RecoveryNotFound(ValueError):
    """A dealer or case does not exist."""


class OpenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dealer_id: str
    as_of: date | None = None


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    revision: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    reviewer: Reviewer
    on: date | None = None
    note: Note = ""


class Followup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on: date
    reviewer: Reviewer
    outcome: Literal["advance", "unresolved", "recovered"] = "advance"
    note: Note = ""


class HistoryEvent(BaseModel):
    on: date
    event: EventType
    actor: str
    owner_id: str
    previous_owner_id: str | None = None
    note: str = ""


class CaseDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    dealer_id: str
    opened_on: date
    clock_on: date
    followup_due_on: date
    next_escalation_on: date | None
    owner_id: str
    status: CaseStatus
    review_status: ReviewStatus
    detection: Detection
    review: DraftReview
    history: list[HistoryEvent]


class OutboxItem(Draft):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    queued_on: date
    approved_by: str
    simulated: Literal[True] = True


class WorkflowState(TypedDict, total=False):
    dealer_id: str
    as_of: date
    detection: Detection
    review: DraftReview
    owner_id: str


class WorkflowContext(TypedDict):
    session: Session


def detect_dealer(state: WorkflowState, runtime: Runtime[WorkflowContext]) -> dict:
    items = detect(runtime.context["session"], state["as_of"], state["dealer_id"])
    if not items:
        raise RecoveryNotFound("Dealer not found.")
    return {"detection": items[0]}


def detection_route(state: WorkflowState) -> Literal["engage", "end"]:
    return "engage" if state["detection"].flagged else "end"


def draft_outreach(state: WorkflowState, runtime: Runtime[WorkflowContext]) -> dict:
    session = runtime.context["session"]
    dealer = session.get(Dealer, state["dealer_id"])
    detection = state["detection"]
    offers = eligible_offers(session, dealer, detection, state["as_of"])
    return {"review": prepare_review(dealer, detection, offers[0] if offers else None)}


def get_manager(session: Session, owner: Employee) -> Employee:
    manager = session.get(Employee, owner.manager_id) if owner.manager_id else None
    if manager is None:
        raise RecoveryConflict("The assigned employee has no manager in the sales hierarchy.")
    return manager


def route_case(state: WorkflowState, runtime: Runtime[WorkflowContext]) -> dict:
    session = runtime.context["session"]
    dealer = session.get(Dealer, state["dealer_id"])
    owner = session.get(Employee, dealer.fso_id)
    if owner is None or owner.role != "FSO":
        raise RecoveryConflict("The dealer does not have a field sales officer in the sales hierarchy.")
    detection = state["detection"]
    decline = -(detection.recent.seasonal_change_pct or 0)
    if detection.high_value_inactive or decline >= 20:
        owner = get_manager(session, owner)
        if owner.role != "ASM":
            raise RecoveryConflict("The field sales officer does not report to an area sales manager.")
    if detection.high_value_inactive or decline > 30:
        owner = get_manager(session, owner)
        if owner.role != "RSM":
            raise RecoveryConflict("The area sales manager does not report to a regional sales manager.")
    return {"owner_id": owner.employee_id}


builder = StateGraph(WorkflowState, context_schema=WorkflowContext)
builder.add_node("detect", detect_dealer)
builder.add_node("engage", draft_outreach)
builder.add_node("route", route_case)
builder.add_edge(START, "detect")
builder.add_conditional_edges("detect", detection_route, {"engage": "engage", "end": END})
builder.add_edge("engage", "route")
builder.add_edge("route", END)
graph = builder.compile()


def case_key(dealer_id: str, as_of: date) -> str:
    return f"{dealer_id}-{as_of.isoformat()}"


def open_case(session: Session, dealer_id: str, as_of: date) -> RecoveryCase:
    key = case_key(dealer_id, as_of)
    existing = session.get(RecoveryCase, key)
    if existing is not None:
        return existing
    # The graph stops with a draft ready for review. The database is the durable approval boundary.
    state = graph.invoke({"dealer_id": dealer_id, "as_of": as_of}, context={"session": session})
    if not state["detection"].flagged:
        raise RecoveryConflict("This snapshot does not flag the dealer for recovery.")
    settings = get_settings()
    case = RecoveryCase(case_id=key, dealer_id=dealer_id, opened_on=as_of, clock_on=as_of,
                        followup_due_on=as_of + timedelta(days=settings.followup_days),
                        next_escalation_on=as_of + timedelta(days=settings.escalate_after_days),
                        owner_id=state["owner_id"], status="open", review_status="pending",
                        detection=state["detection"].model_dump(mode="json"),
                        review=state["review"].model_dump(mode="json"), history=[])
    append_event(case, "opened", "workflow")
    session.add(case)
    return case


def append_event(case: RecoveryCase, event: EventType, actor: str,
                 note: str = "", previous_owner_id: str | None = None) -> None:
    record = HistoryEvent(on=case.clock_on, event=event, actor=actor, note=note,
                          owner_id=case.owner_id, previous_owner_id=previous_owner_id)
    case.history = [*case.history, record.model_dump(mode="json")]


def set_clock(case: RecoveryCase, on: date) -> None:
    if on < case.clock_on:
        raise RecoveryConflict("The demo clock cannot move backwards.")
    case.clock_on = on


def escalate_if_due(session: Session, case: RecoveryCase, reviewer: str) -> None:
    if case.next_escalation_on is None or case.clock_on < case.next_escalation_on:
        return
    owner = session.get(Employee, case.owner_id)
    if owner.role == "NH":
        case.next_escalation_on = None
        return
    manager = get_manager(session, owner)
    case.owner_id = manager.employee_id
    case.status = "escalated"
    case.next_escalation_on = (None if manager.role == "NH" else
                              case.clock_on + timedelta(days=get_settings().escalate_after_days))
    append_event(case, "escalated", reviewer, "Case remained unresolved at the escalation deadline.",
                 previous_owner_id=owner.employee_id)


def decide_review(session: Session, case: RecoveryCase, request: ReviewDecision) -> None:
    review = DraftReview.model_validate(case.review)
    if request.revision != review.revision:
        raise RecoveryConflict("The approval must reference the current draft revision.")
    desired: Literal["approved", "rejected"] = "approved" if request.decision == "approve" else "rejected"
    if case.review_status == desired:
        return
    if case.review_status != "pending" or case.status == "recovered":
        raise RecoveryConflict("This case no longer has a pending review.")
    set_clock(case, request.on or case.clock_on)
    if desired == "approved":
        dealer = session.get(Dealer, case.dealer_id)
        detection = Detection.model_validate(case.detection)
        if not review_is_current(session, dealer, detection, review, case.clock_on):
            raise RecoveryConflict("Offer terms, contact details or channel consent have changed.")
        if case.status == "open":
            case.status = "engaged"

    case.review_status = desired
    append_event(case, desired, request.reviewer, request.note)
    escalate_if_due(session, case, request.reviewer)
    # Claim the reviewed state with an optimistic version check before inserting outbox rows.
    session.flush()
    if desired == "approved":
        for draft in review.messages:
            session.add(RecoveryOutboxMessage(case_id=case.case_id, queued_on=case.clock_on,
                                             approved_by=request.reviewer, **draft.model_dump()))


def record_followup(session: Session, case: RecoveryCase, request: Followup) -> None:
    if case.status == "recovered":
        if request.outcome == "recovered" and request.on == case.clock_on:
            return
        raise RecoveryConflict("The case is already recovered.")
    previous_date = case.clock_on
    set_clock(case, request.on)
    if request.outcome == "recovered":
        if not request.note:
            raise RecoveryConflict("Record the evidence for the recovery outcome in the note.")
        case.status = "recovered"
        case.next_escalation_on = None
        append_event(case, "recovered", request.reviewer, request.note)
        return
    if request.outcome == "unresolved":
        if case.clock_on < case.followup_due_on:
            raise RecoveryConflict("The scheduled follow-up is not due yet.")
        event = HistoryEvent(on=case.clock_on, event="unresolved", actor=request.reviewer,
                             owner_id=case.owner_id, note=request.note)
        already_recorded = any(
            entry["on"] == case.clock_on.isoformat() and entry["event"] == "unresolved"
            and entry["actor"] == request.reviewer and entry["note"] == request.note
            for entry in case.history
        )
        if not already_recorded:
            case.history = [*case.history, event.model_dump(mode="json")]
    elif previous_date != case.clock_on:
        append_event(case, "clock_advanced", request.reviewer, request.note)
    escalate_if_due(session, case, request.reviewer)
