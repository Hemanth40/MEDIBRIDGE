"""Backend-enforced procurement request state machine."""

from enum import Enum

from app.core.exceptions import InvalidStateTransitionError


class ProcurementStatus(str, Enum):
    CREATED = "CREATED"
    SENT_TO_PARTNER = "SENT_TO_PARTNER"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    STOCK_RESERVED = "STOCK_RESERVED"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    PICKED_UP = "PICKED_UP"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


ALLOWED_PROCUREMENT_TRANSITIONS: dict[ProcurementStatus, frozenset[ProcurementStatus]] = {
    ProcurementStatus.CREATED: frozenset(
        {ProcurementStatus.SENT_TO_PARTNER, ProcurementStatus.CANCELLED}
    ),
    ProcurementStatus.SENT_TO_PARTNER: frozenset(
        {
            ProcurementStatus.ACCEPTED,
            ProcurementStatus.REJECTED,
            ProcurementStatus.EXPIRED,
            ProcurementStatus.CANCELLED,
        }
    ),
    ProcurementStatus.ACCEPTED: frozenset(
        {ProcurementStatus.STOCK_RESERVED, ProcurementStatus.CANCELLED}
    ),
    ProcurementStatus.STOCK_RESERVED: frozenset(
        {ProcurementStatus.READY_FOR_PICKUP, ProcurementStatus.CANCELLED}
    ),
    ProcurementStatus.READY_FOR_PICKUP: frozenset(
        {ProcurementStatus.PICKED_UP, ProcurementStatus.CANCELLED}
    ),
    ProcurementStatus.PICKED_UP: frozenset({ProcurementStatus.COMPLETED}),
    ProcurementStatus.REJECTED: frozenset(),
    ProcurementStatus.EXPIRED: frozenset(),
    ProcurementStatus.CANCELLED: frozenset(),
    ProcurementStatus.COMPLETED: frozenset(),
}


def assert_procurement_transition(
    current: str, target: ProcurementStatus
) -> ProcurementStatus:
    current_enum = ProcurementStatus(current)
    allowed = ALLOWED_PROCUREMENT_TRANSITIONS.get(current_enum, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition procurement request from {current_enum.value} to {target.value}.",
            details={
                "current": current_enum.value,
                "target": target.value,
                "allowed": sorted(s.value for s in allowed),
            },
        )
    return target
