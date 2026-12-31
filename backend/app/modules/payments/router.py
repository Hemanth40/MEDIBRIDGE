"""FastAPI routes for payments, signed idempotent webhooks, refunds, and partner settlements."""

import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.payments.schemas import (
    AdminProcessRefundRequest,
    InitiatePaymentRequest,
    OrderBillingOut,
    PartnerSettlementOut,
    PaymentOut,
    RefundOut,
    SimulatePaymentRequest,
    UpdateSettlementStatusRequest,
    WebhookResultOut,
)
from app.modules.payments.service import PaymentService

router = APIRouter(tags=["payments"])


@router.get("/payments/orders/{order_id}", response_model=OrderBillingOut)
async def get_order_billing(
    order_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> OrderBillingOut:
    return await PaymentService(db).get_order_billing(principal, order_id)


@router.post(
    "/payments/orders/{order_id}/initiate",
    response_model=PaymentOut,
    status_code=status.HTTP_201_CREATED,
)
async def initiate_payment(
    order_id: uuid.UUID,
    payload: InitiatePaymentRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> PaymentOut:
    return await PaymentService(db).initiate_payment(
        principal, order_id, payload.idempotency_key
    )


@router.post(
    "/payments/orders/{order_id}/simulate-success",
    response_model=PaymentOut,
)
async def simulate_payment_success(
    order_id: uuid.UUID,
    payload: SimulatePaymentRequest,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> PaymentOut:
    return await PaymentService(db).simulate_payment_success(principal, order_id, payload)


@router.post("/payments/webhooks/{provider}", response_model=WebhookResultOut)
async def payment_webhook(
    provider: str,
    request: Request,
    x_medibridge_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> WebhookResultOut:
    raw_body = await request.body()
    return await PaymentService(db).handle_webhook(
        provider=provider,
        raw_body=raw_body,
        signature_header=x_medibridge_signature,
    )


@router.get("/admin/refunds", response_model=list[RefundOut])
async def list_admin_refunds(
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[RefundOut]:
    return await PaymentService(db).list_admin_refunds()


@router.post("/admin/refunds/{refund_id}/process", response_model=RefundOut)
async def process_admin_refund(
    refund_id: uuid.UUID,
    payload: AdminProcessRefundRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> RefundOut:
    return await PaymentService(db).admin_process_refund(admin, refund_id, payload)


@router.get("/admin/settlements", response_model=list[PartnerSettlementOut])
async def list_admin_settlements(
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[PartnerSettlementOut]:
    return await PaymentService(db).list_admin_settlements()


@router.post(
    "/admin/settlements/{settlement_id}/status",
    response_model=PartnerSettlementOut,
)
async def update_settlement_status(
    settlement_id: uuid.UUID,
    payload: UpdateSettlementStatusRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> PartnerSettlementOut:
    return await PaymentService(db).update_settlement_status(admin, settlement_id, payload)


@router.get("/partner/settlements", response_model=list[PartnerSettlementOut])
async def list_my_partner_settlements(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> list[PartnerSettlementOut]:
    return await PaymentService(db).list_partner_settlements(principal)
