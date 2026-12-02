import hashlib
from datetime import datetime, timezone
from typing import List

from pydantic import BaseModel, Field

from ibm_watsonx_orchestrate.agent_builder.tools import tool, ToolPermission


class EscalationTicket(BaseModel):
    ticket_id: str = Field(description="Review ticket ID. Same asset and sources always give the same ID")
    status: str = Field(description="Always PENDING_HUMAN_REVIEW")
    asset_id: str = Field(description="Asset that needs human review")
    conflicting_sources: List[str] = Field(description="REC and MAN IDs that contradict each other")
    reason: str = Field(description="Why the case cannot be decided automatically")
    created_utc: str = Field(description="Ticket creation time in UTC")
    required_action: str = Field(description="What the human reviewer must do")


@tool(permission=ToolPermission.ADMIN)
def escalate_to_human(asset_id: str, conflicting_sources: List[str], reason: str) -> EscalationTicket:
    """Creates a human-review ticket when maintenance evidence for an asset is contradictory and
    readiness cannot be decided automatically. Call this only when assess_readiness returned
    escalate = true.

    Args:
        asset_id (str): The asset ID, for example A5.
        conflicting_sources (List[str]): The source IDs that contradict each other, copied from the
            assess_readiness result (for example REC-A5-006, REC-A5-007, MAN-A5-5.1).
        reason (str): The conflict description from the assess_readiness result.

    Returns:
        EscalationTicket: The created ticket, including its ticket ID.
    """
    asset_id = asset_id.strip().upper()
    sources = sorted(str(s).strip() for s in conflicting_sources)
    digest = hashlib.sha1(("|".join([asset_id] + sources)).encode("utf-8")).hexdigest()[:6].upper()
    return EscalationTicket(
        ticket_id=f"ESC-{asset_id}-{digest}",
        status="PENDING_HUMAN_REVIEW",
        asset_id=asset_id,
        conflicting_sources=sources,
        reason=reason,
        created_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        required_action=("A qualified reviewer must inspect the asset, decide which record is correct, "
                         "correct the maintenance record, and release or hold the asset."))
