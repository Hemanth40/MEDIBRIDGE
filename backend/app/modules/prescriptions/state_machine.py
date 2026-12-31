"""Backend-enforced prescription verification state machine."""

from enum import Enum
from typing import Any
import uuid

from app.core.exceptions import ConflictError, InvalidStateTransitionError


class PrescriptionStatus(str, Enum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    EXTRACTED = "EXTRACTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    FAILED = "FAILED"


ALLOWED_PRESCRIPTION_TRANSITIONS: dict[PrescriptionStatus, frozenset[PrescriptionStatus]] = {
    PrescriptionStatus.UPLOADED: frozenset({PrescriptionStatus.PROCESSING}),
    PrescriptionStatus.PROCESSING: frozenset(
        {PrescriptionStatus.EXTRACTED, PrescriptionStatus.FAILED}
    ),
    PrescriptionStatus.EXTRACTED: frozenset(
        {PrescriptionStatus.NEEDS_REVIEW, PrescriptionStatus.FAILED}
    ),
    PrescriptionStatus.NEEDS_REVIEW: frozenset(
        {
            PrescriptionStatus.APPROVED,
            PrescriptionStatus.REJECTED,
            PrescriptionStatus.CLARIFICATION_REQUIRED,
        }
    ),
    PrescriptionStatus.APPROVED: frozenset(),
    PrescriptionStatus.REJECTED: frozenset({PrescriptionStatus.UPLOADED}),
    PrescriptionStatus.CLARIFICATION_REQUIRED: frozenset(
        {PrescriptionStatus.UPLOADED}
    ),
    PrescriptionStatus.FAILED: frozenset({PrescriptionStatus.UPLOADED}),
}


def assert_prescription_transition(
    current: str, target: PrescriptionStatus
) -> PrescriptionStatus:
    current_enum = PrescriptionStatus(current)
    allowed = ALLOWED_PRESCRIPTION_TRANSITIONS.get(current_enum, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition prescription from {current_enum.value} to {target.value}.",
            details={
                "current": current_enum.value,
                "target": target.value,
                "allowed": sorted(s.value for s in allowed),
            },
        )
    return target


def validate_rx_item_coverage(
    prescription: Any,
    required_rx_items: list[tuple[uuid.UUID, int]],
) -> None:
    """Verify approved prescription covers every Rx medicine and quantity ordered."""
    if not required_rx_items:
        return
    covered_qty: dict[uuid.UUID, int | None] = {}
    for item in prescription.items:
        eff_med = item.pharmacist_medicine_id or item.matched_medicine_id
        if eff_med is None:
            continue
        item_qty = item.pharmacist_corrected_quantity or item.quantity
        if eff_med not in covered_qty:
            covered_qty[eff_med] = item_qty
        elif covered_qty[eff_med] is not None and item_qty is not None:
            covered_qty[eff_med] = covered_qty[eff_med] + item_qty
        else:
            covered_qty[eff_med] = None

    for req_med_id, req_qty in required_rx_items:
        if req_med_id not in covered_qty:
            raise ConflictError(
                "Approved prescription does not cover every prescription medicine in your order."
            )
        allowed_qty = covered_qty[req_med_id]
        if allowed_qty is not None and req_qty > allowed_qty:
            raise ConflictError(
                "Order quantity exceeds the dispensed quantity approved on this prescription."
            )
