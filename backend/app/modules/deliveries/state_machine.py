"""Backend-enforced delivery lifecycle state machine."""

from enum import Enum

from app.core.exceptions import InvalidStateTransitionError


class DeliveryStatus(str, Enum):
    ASSIGNED = "ASSIGNED"
    ACCEPTED = "ACCEPTED"
    ARRIVED_AT_PICKUP = "ARRIVED_AT_PICKUP"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    ARRIVED_AT_CUSTOMER = "ARRIVED_AT_CUSTOMER"
    AWAITING_POD = "AWAITING_POD"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ALLOWED_DELIVERY_TRANSITIONS: dict[DeliveryStatus, frozenset[DeliveryStatus]] = {
    DeliveryStatus.ASSIGNED: frozenset(
        {
            DeliveryStatus.ACCEPTED,
            DeliveryStatus.CANCELLED,
        }
    ),
    DeliveryStatus.ACCEPTED: frozenset(
        {
            DeliveryStatus.ARRIVED_AT_PICKUP,
            DeliveryStatus.CANCELLED,
        }
    ),
    DeliveryStatus.ARRIVED_AT_PICKUP: frozenset(
        {
            DeliveryStatus.PICKED_UP,
            DeliveryStatus.CANCELLED,
        }
    ),
    DeliveryStatus.PICKED_UP: frozenset(
        {
            DeliveryStatus.IN_TRANSIT,
            DeliveryStatus.FAILED,
        }
    ),
    DeliveryStatus.IN_TRANSIT: frozenset(
        {
            DeliveryStatus.ARRIVED_AT_CUSTOMER,
            DeliveryStatus.AWAITING_POD,
            DeliveryStatus.FAILED,
        }
    ),
    DeliveryStatus.ARRIVED_AT_CUSTOMER: frozenset(
        {
            DeliveryStatus.AWAITING_POD,
            DeliveryStatus.DELIVERED,
            DeliveryStatus.FAILED,
        }
    ),
    DeliveryStatus.AWAITING_POD: frozenset(
        {
            DeliveryStatus.DELIVERED,
            DeliveryStatus.FAILED,
        }
    ),
    DeliveryStatus.FAILED: frozenset({DeliveryStatus.ASSIGNED}),
    DeliveryStatus.DELIVERED: frozenset(),
    DeliveryStatus.CANCELLED: frozenset(),
}


def assert_delivery_transition(
    current: str, target: DeliveryStatus
) -> DeliveryStatus:
    current_enum = DeliveryStatus(current)
    allowed = ALLOWED_DELIVERY_TRANSITIONS.get(current_enum, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition delivery from {current_enum.value} to {target.value}.",
            details={
                "current": current_enum.value,
                "target": target.value,
                "allowed": sorted(s.value for s in allowed),
            },
        )
    return target
