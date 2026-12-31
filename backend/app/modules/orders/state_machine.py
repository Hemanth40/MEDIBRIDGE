"""Backend-enforced parent order state machine."""

from enum import Enum

from app.core.exceptions import InvalidStateTransitionError


class OrderStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    AWAITING_PHARMACIST = "AWAITING_PHARMACIST"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PROCESSING = "PROCESSING"
    PARTIALLY_FULFILLED = "PARTIALLY_FULFILLED"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    REFUND_PENDING = "REFUND_PENDING"
    REFUNDED = "REFUNDED"


ALLOWED_ORDER_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING_REVIEW: frozenset(
        {
            OrderStatus.AWAITING_PHARMACIST,
            OrderStatus.APPROVED,
            OrderStatus.REJECTED,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.AWAITING_PHARMACIST: frozenset(
        {
            OrderStatus.APPROVED,
            OrderStatus.REJECTED,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.APPROVED: frozenset(
        {
            OrderStatus.PROCESSING,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.REJECTED: frozenset({OrderStatus.REFUND_PENDING}),
    OrderStatus.PROCESSING: frozenset(
        {
            OrderStatus.PARTIALLY_FULFILLED,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.COMPLETED,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.PARTIALLY_FULFILLED: frozenset(
        {
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.COMPLETED,
            OrderStatus.CANCELLED,
        }
    ),
    OrderStatus.OUT_FOR_DELIVERY: frozenset(
        {
            OrderStatus.PROCESSING,
            OrderStatus.PARTIALLY_FULFILLED,
            OrderStatus.COMPLETED,
            OrderStatus.CANCELLED,
            OrderStatus.REFUND_PENDING,
        }
    ),
    OrderStatus.COMPLETED: frozenset(),
    OrderStatus.CANCELLED: frozenset({OrderStatus.REFUND_PENDING}),
    OrderStatus.REFUND_PENDING: frozenset({OrderStatus.REFUNDED}),
    OrderStatus.REFUNDED: frozenset(),
}


def assert_order_transition(current: str, target: OrderStatus) -> OrderStatus:
    """Validate parent order status transition or raise 409 Conflict."""
    current_enum = OrderStatus(current)
    allowed = ALLOWED_ORDER_TRANSITIONS.get(current_enum, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition order from {current_enum.value} to {target.value}.",
            details={
                "current": current_enum.value,
                "target": target.value,
                "allowed": sorted(s.value for s in allowed),
            },
        )
    return target
