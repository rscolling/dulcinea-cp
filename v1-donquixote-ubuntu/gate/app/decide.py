"""Committee decision logic — the HITL control point.

Maps the committee's choice to a bus transition. The bus enforces that the actor
is the committee and that identity + reasoning are recorded; this module is the
thin, testable translation from a human decision to that enforced transition.

Decision options (../../agents/hitl-gate.md):
  GRANT            -> APPROVED        (privileges granted)
  GRANT_WITH_FPPE  -> DEFERRED_FPPE   (granted with a focused-evaluation plan)
  DENY             -> DENIED
  DEFER            -> PSV             (returned for rework: resolve discrepancy /
                                       re-verify an unreachable credential)
`override=True` flags a decision that disagrees with the system recommendation;
the bus logs it as an `override` event. APPROVED/DENIED/DEFERRED_FPPE auto-close.
"""

from __future__ import annotations

from typing import Any

from .busclient import BusClient

DECISION_TO_STATE: dict[str, str] = {
    "GRANT": "APPROVED",
    "GRANT_WITH_FPPE": "DEFERRED_FPPE",
    "DENY": "DENIED",
    "DEFER": "PSV",
}


class DecisionError(ValueError):
    pass


async def submit_decision(
    bus: BusClient,
    file_id: str,
    decision: str,
    decided_by: str,
    reasoning: str,
    override: bool = False,
    conditions: str | None = None,
) -> dict[str, Any]:
    decision = (decision or "").upper()
    if decision not in DECISION_TO_STATE:
        raise DecisionError(f"unknown decision {decision!r}; expected {list(DECISION_TO_STATE)}")
    if not decided_by or not reasoning:
        raise DecisionError("decided_by and reasoning are required (recorded with the decision)")

    payload: dict[str, Any] = {
        "decision": decision,
        "decided_by": decided_by,
        "reasoning": reasoning,
        "override": bool(override),
    }
    if conditions:
        payload["conditions"] = conditions

    reason = f"committee {decision}" + (" (OVERRIDE)" if override else "")
    return await bus.transition(file_id, DECISION_TO_STATE[decision], "committee", reason, payload)
