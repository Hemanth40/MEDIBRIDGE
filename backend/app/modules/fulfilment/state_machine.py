"""Backend-enforced fulfilment package state machine."""

from enum import Enum

from app.core.exceptions import InvalidStateTransitionError


class FulfilmentStatus(str, Enum):
    CREATED = "CREATED"
    STOCK_CHECK = "STOCK_CHECK"
    AWAITING_PARTNER_CONFIRMATION = "AWAITING_PARTNER_CONFIRMATION"
    STOCK_RESERVED = "STOCK_RESERVED"
    PREPARING = "PREPARING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    PICKED_UP = "PICKED_UP"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RETURNED = "RETURNED"


ALLOWED_FULFILMENT_TRANSITIONS: dict[FulfilmentStatus, frozenset[FulfilmentStatus]] = {
    FulfilmentStatus.CREATED: frozenset(
        {FulfilmentStatus.STOCK_CHECK, FulfilmentStatus.CANCELLED}
    ),
    FulfilmentStatus.STOCK_CHECK: frozenset(
        {
            FulfilmentStatus.STOCK_RESERVED,
            FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION,
            FulfilmentStatus.FAILED,
            FulfilmentStatus.CANCELLED,
        }
    ),
    FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION: frozenset(
        {
            FulfilmentStatus.STOCK_RESERVED,
            FulfilmentStatus.STOCK_CHECK,
            FulfilmentStatus.CANCELLED,
        }
    ),
    FulfilmentStatus.STOCK_RESERVED: frozenset(
        {
            FulfilmentStatus.PREPARING,
            FulfilmentStatus.READY_FOR_PICKUP,
            FulfilmentStatus.CANCELLED,
        }
    ),
    FulfilmentStatus.PREPARING: frozenset(
        {FulfilmentStatus.READY_FOR_PICKUP, FulfilmentStatus.CANCELLED}
    ),
    FulfilmentStatus.READY_FOR_PICKUP: frozenset(
        {FulfilmentStatus.PICKED_UP, FulfilmentStatus.CANCELLED}
    ),
    FulfilmentStatus.PICKED_UP: frozenset(
        {FulfilmentStatus.OUT_FOR_DELIVERY, FulfilmentStatus.FAILED}
    ),
    FulfilmentStatus.OUT_FOR_DELIVERY: frozenset(
        {FulfilmentStatus.DELIVERED, FulfilmentStatus.FAILED}
    ),
    FulfilmentStatus.FAILED: frozenset({FulfilmentStatus.RETURNED}),
    FulfilmentStatus.DELIVERED: frozenset(),
    FulfilmentStatus.CANCELLED: frozenset(),
    FulfilmentStatus.RETURNED: frozenset(),
}


def assert_fulfilment_transition(
    current: str, target: FulfilmentStatus
) -> FulfilmentStatus:
    current_enum = FulfilmentStatus(current)
    allowed = ALLOWED_FULFILMENT_TRANSITIONS.get(current_enum, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition fulfilment from {current_enum.value} to {target.value}.",
            details={
                "current": current_enum.value,
                "target": target.value,
                "allowed": sorted(s.value for s in allowed),
            },
        )
    return target
