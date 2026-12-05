"""Lifecycle state-machine validation and privacy-safe review note helpers."""

from __future__ import annotations

from app.engine.redactor import redact_text
from app.models.incident import IncidentStatus

ALLOWED_TRANSITIONS: dict[IncidentStatus, tuple[IncidentStatus, ...]] = {
    "pending_review": ("under_investigation", "confirmed_violation", "false_positive"),
    "under_investigation": ("confirmed_violation", "false_positive"),
    "confirmed_violation": ("resolved", "under_investigation"),
    "false_positive": ("resolved", "under_investigation"),
    "resolved": ("under_investigation",),
}


def allowed_next_statuses(current: IncidentStatus) -> list[IncidentStatus]:
    return list(ALLOWED_TRANSITIONS.get(current, ()))


def validate_transition(current: IncidentStatus, target: IncidentStatus) -> None:
    if current == target:
        raise ValueError(f"Incident is already in status '{current}'.")
    allowed = ALLOWED_TRANSITIONS.get(current, ())
    if target not in allowed:
        raise ValueError(
            f"Invalid lifecycle transition from '{current}' to '{target}'. "
            f"Allowed next states: {', '.join(allowed) or 'none'}."
        )


def sanitize_review_text(raw_text: str) -> str:
    """Validate and redact any customer PII accidentally entered into review notes."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise ValueError("Review note cannot be empty.")
    return redact_text(cleaned).redacted_text
