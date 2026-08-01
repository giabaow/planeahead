# backend/app/api/crew.py
from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime, timezone
from sqlmodel import Session, select
from app.auth.dependencies import get_current_user, require_role
from app.services.db import get_session
from app.models.db import CrewReassignmentProposal
from app.agents.crew_assignment_agent import run_crew_assignment_agent
from app.agents.crew_proposal_writer import write_crew_proposal

router = APIRouter(prefix="/api/crew", tags=["crew"])


@router.get("/check/{crew_member_id}")
async def check_crew(crew_member_id: str, user: dict = Depends(get_current_user)):
    finding, replacement_id = await run_crew_assignment_agent(crew_member_id)

    proposal_id = None
    if finding.hard_block and replacement_id:
        proposal_id = write_crew_proposal(
            crew_member_id=crew_member_id,
            replacement_id=replacement_id,
            reason=finding.summary,
        )

    return {"finding": finding, "proposal_id": proposal_id}


@router.get("/proposals")
def list_proposals(
    session: Session = Depends(get_session),
    user: dict = Depends(require_role("scheduler", "admin")),
):
    proposals = session.exec(
        select(CrewReassignmentProposal).where(CrewReassignmentProposal.status == "pending")
    ).all()
    return proposals


@router.post("/proposals/{proposal_id}/approve")
def approve_proposal(
    proposal_id: str,
    session: Session = Depends(get_session),
    user: dict = Depends(require_role("scheduler", "admin")),
):
    proposal = session.get(CrewReassignmentProposal, proposal_id)
    if not proposal:
        raise HTTPException(404, "Proposal not found")
    if proposal.status != "pending":
        raise HTTPException(400, f"Proposal already {proposal.status}")

    proposal.status = "approved"
    proposal.approved_by = user["sub"]
    proposal.decided_at = datetime.utcnow()
    session.add(proposal)
    session.commit()
    return {"status": "approved", "proposal_id": proposal_id}


@router.post("/proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: str,
    session: Session = Depends(get_session),
    user: dict = Depends(require_role("scheduler", "admin")),
):
    proposal = session.get(CrewReassignmentProposal, proposal_id)
    if not proposal:
        raise HTTPException(404, "Proposal not found")

    proposal.status = "rejected"
    proposal.approved_by = user["sub"]
    proposal.decided_at = datetime.now(timezone.utc)
    session.add(proposal)
    session.commit()
    return {"status": "rejected", "proposal_id": proposal_id}