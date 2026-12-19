"""Strict application-level privacy enforcement (R5).

Shared by BOTH the CLI `view` command and the Django REST Framework API layer.
Never relies on LLM instructions — unauthorized responses omit `technical_solution` completely.
"""
from copy import deepcopy
from typing import Any

ALLOWED_VIEW_ROLES = ("client", "support", "functional", "developer", "admin")


def can_view_technical_solution(
    role: str,
    user_id: str | None = None,
    assigned_to: str | None = None,
) -> bool:
    """Only the exact developer assigned to the ticket may access its technical fix."""
    normalized_role = (role or "").strip().lower()
    if normalized_role != "developer":
        return False
    u = (user_id or "").strip()
    a = (assigned_to or "").strip()
    if not u or not a:
        return False
    return u == a


def filter_prediction_for_viewer(
    prediction: dict[str, Any],
    role: str,
    user_id: str | None = None,
    assigned_to: str | None = None,
) -> dict[str, Any]:
    """Return a role-safe projection of a ticket prediction.

    - `client`: sees safe `solution`, never `technical_solution`.
      If escalated to technical team, receives a neutral escalation message.
    - `support` / `functional` / `admin`: sees safe `solution` and technical flag,
      never `technical_solution`.
    - unassigned `developer`: treated identically to support staff (never sees `technical_solution`).
    - exact assigned `developer`: sees both `solution` and `technical_solution`.
    """
    normalized_role = (role or "").strip().lower()
    if normalized_role not in ALLOWED_VIEW_ROLES:
        raise ValueError(f"Unsupported role '{role}'. Expected one of {ALLOWED_VIEW_ROLES}.")

    authorized_dev = can_view_technical_solution(normalized_role, user_id, assigned_to)
    requires_tech = bool(prediction.get("requires_technical_team", False))
    safe_solution = deepcopy(prediction.get("solution"))

    view: dict[str, Any] = {
        "ticket_id": prediction.get("ticket_id"),
        "viewer_role": normalized_role,
        "solvable_by_ai": deepcopy(prediction.get("solvable_by_ai")),
        "clarity": deepcopy(prediction.get("clarity")),
        "classification": deepcopy(prediction.get("classification")),
        "requires_technical_team": requires_tech,
        "visibility": prediction.get("visibility"),
        "solution": safe_solution,
        "citations": deepcopy(prediction.get("citations", [])),
        "similar_ticket_ids": deepcopy(prediction.get("similar_ticket_ids", [])),
        "confidence": prediction.get("confidence"),
    }

    if normalized_role == "client":
        if requires_tech:
            view["status_message"] = "This ticket has been escalated to our technical team."
    elif not authorized_dev:
        if requires_tech:
            view["status_message"] = (
                "Technical issue assigned for developer investigation. "
                "The private technical fix is restricted to the assigned developer."
            )
    else:
        # Exact assigned developer ONLY
        view["technical_solution"] = deepcopy(prediction.get("technical_solution"))
        view["status_message"] = "Authorized assigned developer view."

    # Explicitly assert restricted field is absent for every unauthorized viewer
    if not authorized_dev:
        view.pop("technical_solution", None)

    return view
