"""The RFQ status state machine.

An enquiry moves through the office in a defined order. Writing that order down
as data - rather than scattering ``if status == ...`` checks through the
endpoints - means:

- an illegal jump (Draft straight to Won) is impossible by construction;
- the frontend can ask what the next legal steps are instead of hard-coding them;
- the workflow can be changed in one place.
"""

from __future__ import annotations

from app.core.errors import InvalidInputError
from app.models.enums import RFQStatus

#: Which statuses may follow each status.
ALLOWED_TRANSITIONS: dict[RFQStatus, set[RFQStatus]] = {
    RFQStatus.DRAFT: {RFQStatus.PROCESSING, RFQStatus.NEEDS_REVIEW, RFQStatus.CANCELLED},
    RFQStatus.PROCESSING: {
        RFQStatus.NEEDS_REVIEW,
        RFQStatus.READY_FOR_COSTING,
        RFQStatus.DRAFT,
        RFQStatus.CANCELLED,
    },
    RFQStatus.NEEDS_REVIEW: {
        RFQStatus.READY_FOR_COSTING,
        RFQStatus.PROCESSING,
        RFQStatus.CANCELLED,
    },
    RFQStatus.READY_FOR_COSTING: {
        RFQStatus.QUOTED,
        RFQStatus.NEEDS_REVIEW,
        RFQStatus.CANCELLED,
    },
    RFQStatus.QUOTED: {RFQStatus.WON, RFQStatus.LOST, RFQStatus.READY_FOR_COSTING},
    # Terminal states. An enquiry that is won, lost or cancelled stays that way;
    # anything new is a new enquiry, so the history stays truthful.
    RFQStatus.WON: set(),
    RFQStatus.LOST: set(),
    RFQStatus.CANCELLED: set(),
}


def can_transition(current: RFQStatus, target: RFQStatus) -> bool:
    """Is this status change allowed?"""
    return target in ALLOWED_TRANSITIONS.get(current, set())


def next_statuses(current: RFQStatus) -> list[RFQStatus]:
    """The legal next steps, for the frontend to offer as buttons."""
    return sorted(ALLOWED_TRANSITIONS.get(current, set()), key=lambda s: s.value)


def assert_transition(current: RFQStatus, target: RFQStatus) -> None:
    """Raise a readable error if a status change is not allowed."""
    if current == target:
        return
    if not can_transition(current, target):
        allowed = next_statuses(current)
        allowed_text = ", ".join(s.value for s in allowed) if allowed else "none (final status)"
        raise InvalidInputError(
            f"An enquiry that is '{current.value}' cannot move to '{target.value}'. "
            f"Allowed next steps: {allowed_text}."
        )
