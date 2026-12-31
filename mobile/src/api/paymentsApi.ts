import { apiRequest } from './client';
import {
  OrderBilling,
  PartnerSettlement,
  PaymentRecord,
  RefundRecord,
} from '../types/phase8';

export const paymentsApi = {
  getOrderBilling: (orderId: string) =>
    apiRequest<OrderBilling>(`/payments/orders/${orderId}`),

  initiatePayment: (orderId: string, idempotency_key: string) =>
    apiRequest<PaymentRecord>(`/payments/orders/${orderId}/initiate`, {
      method: 'POST',
      body: JSON.stringify({ idempotency_key }),
    }),

  simulateSuccess: (orderId: string, idempotency_key?: string) =>
    apiRequest<PaymentRecord>(`/payments/orders/${orderId}/simulate-success`, {
      method: 'POST',
      body: JSON.stringify({ idempotency_key }),
    }),

  listAdminRefunds: () => apiRequest<RefundRecord[]>('/admin/refunds'),

  processRefund: (refundId: string, external_refund_ref?: string) =>
    apiRequest<RefundRecord>(`/admin/refunds/${refundId}/process`, {
      method: 'POST',
      body: JSON.stringify({ external_refund_ref }),
    }),

  listAdminSettlements: () =>
    apiRequest<PartnerSettlement[]>('/admin/settlements'),

  updateSettlementStatus: (
    settlementId: string,
    status: 'APPROVED' | 'SETTLED'
  ) =>
    apiRequest<PartnerSettlement>(`/admin/settlements/${settlementId}/status`, {
      method: 'POST',
      body: JSON.stringify({ status }),
    }),

  listPartnerSettlements: () =>
    apiRequest<PartnerSettlement[]>('/partner/settlements'),
};
