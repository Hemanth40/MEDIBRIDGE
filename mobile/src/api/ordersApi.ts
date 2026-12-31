import { apiRequest } from './client';
import { Cart, Order } from '../types/commerce';

export interface CheckoutPayload {
  delivery_address_id: string;
  handover_mode: 'DOORSTEP' | 'MEET_AT_LOCATION';
  meet_latitude?: string;
  meet_longitude?: string;
  meet_landmark?: string;
  prescription_id?: string;
  payment_method: 'COD' | 'SIMULATED' | 'GATEWAY';
}

export interface OrderPolicy {
  allow_orders_without_prescription: boolean;
  testing_mode: boolean;
}

export const ordersApi = {
  getOrderPolicy: () => apiRequest<OrderPolicy>('/orders/policy'),

  updateOrderPolicy: (allowOrdersWithoutPrescription: boolean) =>
    apiRequest<OrderPolicy>('/admin/settings/order-policy', {
      method: 'PATCH',
      body: JSON.stringify({
        allow_orders_without_prescription: allowOrdersWithoutPrescription,
      }),
    }),

  getCart: () => apiRequest<Cart>('/cart'),

  addCartItem: (medicine_id: string, quantity = 1) =>
    apiRequest<Cart>('/cart/items', {
      method: 'POST',
      body: JSON.stringify({ medicine_id, quantity }),
    }),

  updateCartItem: (itemId: string, quantity: number) =>
    apiRequest<Cart>(`/cart/items/${itemId}`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (itemId: string) =>
    apiRequest<Cart>(`/cart/items/${itemId}`, {
      method: 'DELETE',
    }),

  checkout: (payload: CheckoutPayload) =>
    apiRequest<Order>('/orders/checkout', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listMyOrders: () => apiRequest<Order[]>('/orders'),

  getOrder: (orderId: string) => apiRequest<Order>(`/orders/${orderId}`),

  cancelOrder: (orderId: string, reason: string) =>
    apiRequest<Order>(`/orders/${orderId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  listAdminOrders: (status?: string) =>
    apiRequest<Order[]>(
      status ? `/admin/orders?status=${encodeURIComponent(status)}` : '/admin/orders'
    ),

  adminReviewOrder: (
    orderId: string,
    payload: { decision: 'APPROVED' | 'REJECTED'; remarks?: string }
  ) =>
    apiRequest<Order>(`/admin/orders/${orderId}/review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
