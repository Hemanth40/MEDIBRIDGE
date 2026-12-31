"""FastAPI endpoints for customer shopping cart, checkout, and order lifecycle."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, get_current_principal, require_roles
from app.modules.orders.schemas import (
    AdminOrderDecisionRequest,
    CartItemAddRequest,
    CartItemUpdateRequest,
    CartOut,
    CheckoutRequest,
    OrderCancelRequest,
    OrderOut,
    OrderPolicyOut,
    OrderPolicyUpdateRequest,
)
from app.modules.orders.service import OrderService
from app.modules.prescriptions.schemas import AttachPrescriptionRequest

router = APIRouter(tags=["orders"])


@router.get("/cart", response_model=CartOut)
async def get_cart(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CartOut:
    return await OrderService(db).get_cart(principal)


@router.post("/cart/items", response_model=CartOut, status_code=status.HTTP_201_CREATED)
async def add_cart_item(
    payload: CartItemAddRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CartOut:
    return await OrderService(db).add_cart_item(principal, payload)


@router.patch("/cart/items/{item_id}", response_model=CartOut)
async def update_cart_item(
    item_id: uuid.UUID,
    payload: CartItemUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CartOut:
    return await OrderService(db).update_cart_item(principal, item_id, payload)


@router.delete("/cart/items/{item_id}", response_model=CartOut)
async def remove_cart_item(
    item_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CartOut:
    return await OrderService(db).remove_cart_item(principal, item_id)


@router.post(
    "/orders/checkout",
    response_model=OrderOut,
    status_code=status.HTTP_201_CREATED,
)
async def checkout(
    payload: CheckoutRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    return await OrderService(db).checkout(principal, payload)


@router.get("/orders/policy", response_model=OrderPolicyOut)
async def get_order_policy(
    _principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> OrderPolicyOut:
    return await OrderService(db).get_order_policy()


@router.patch("/admin/settings/order-policy", response_model=OrderPolicyOut)
async def update_order_policy(
    payload: OrderPolicyUpdateRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> OrderPolicyOut:
    return await OrderService(db).update_order_policy(admin, payload)


@router.get("/orders", response_model=list[OrderOut])
async def list_my_orders(
    limit: int = Query(default=100, ge=1, le=500),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> list[OrderOut]:
    return await OrderService(db).list_my_orders(principal, limit=limit)


@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    return await OrderService(db).get_order(principal, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(
    order_id: uuid.UUID,
    payload: OrderCancelRequest,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    return await OrderService(db).cancel_order(principal, order_id, payload)


@router.post("/orders/{order_id}/attach-prescription", response_model=OrderOut)
async def attach_prescription_to_order(
    order_id: uuid.UUID,
    payload: AttachPrescriptionRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    return await OrderService(db).attach_prescription(
        principal, order_id, payload.prescription_id
    )


@router.get("/admin/orders", response_model=list[OrderOut])
async def list_admin_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[OrderOut]:
    return await OrderService(db).list_admin_orders(status=status_filter, limit=limit)


@router.post("/admin/orders/{order_id}/review", response_model=OrderOut)
async def admin_review_order(
    order_id: uuid.UUID,
    payload: AdminOrderDecisionRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    return await OrderService(db).admin_review_order(admin, order_id, payload)
