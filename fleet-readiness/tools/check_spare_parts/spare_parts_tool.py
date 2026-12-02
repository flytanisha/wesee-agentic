import json
import os
from typing import List

from pydantic import BaseModel, Field

from ibm_watsonx_orchestrate.agent_builder.tools import tool, ToolPermission


class PartRequest(BaseModel):
    part_id: str = Field(description="Part ID exactly as written in the manual, for example PART-HYD-0042")
    required_quantity: int = Field(description="Quantity the manual says the task needs")


class PartStatus(BaseModel):
    part_id: str = Field(description="Part ID. Also the source ID to cite for this stock figure")
    description: str = Field(description="Part description, or UNKNOWN PART if the ID is not in the inventory")
    required_quantity: int = Field(description="Quantity requested")
    on_hand: int = Field(description="Quantity in stock")
    shortage: int = Field(description="Missing quantity. 0 when stock is sufficient")
    status: str = Field(description="OK, SHORT, or UNKNOWN_PART")


class SparePartsResult(BaseModel):
    as_of: str = Field(description="Date of the inventory snapshot")
    parts: List[PartStatus] = Field(description="One entry per requested part")
    any_shortage: bool = Field(description="True if at least one requested part is SHORT or UNKNOWN_PART")


@tool(permission=ToolPermission.READ_ONLY)
def check_spare_parts(parts: List[PartRequest]) -> SparePartsResult:
    """Checks spare-parts stock for the parts a maintenance task needs.

    Args:
        parts (List[PartRequest]): The parts to check. Each item has a part_id and the required_quantity.

    Returns:
        SparePartsResult: On-hand quantity, shortage and status for each requested part, with the inventory date.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts_inventory.json")
    with open(path, encoding="utf-8") as f:
        inventory = json.load(f)
    stock = {p["part_id"]: p for p in inventory["parts"]}

    results = []
    for raw in parts:
        # The platform may pass list items as plain dicts instead of PartRequest objects.
        req = raw if isinstance(raw, PartRequest) else PartRequest(**raw)
        item = stock.get(req.part_id)
        if item is None:
            results.append(PartStatus(part_id=req.part_id, description="UNKNOWN PART",
                                      required_quantity=req.required_quantity, on_hand=0,
                                      shortage=req.required_quantity, status="UNKNOWN_PART"))
            continue
        shortage = max(0, req.required_quantity - item["on_hand"])
        results.append(PartStatus(part_id=req.part_id, description=item["description"],
                                  required_quantity=req.required_quantity, on_hand=item["on_hand"],
                                  shortage=shortage, status="SHORT" if shortage else "OK"))
    return SparePartsResult(as_of=inventory["as_of"], parts=results,
                            any_shortage=any(r.status != "OK" for r in results))
