import { apiRequest } from './client';
import {
  AllocationPlan,
  Fulfilment,
  OrderAllocationResult,
  PartnerCandidate,
} from '../types/commerce';

export const fulfilmentApi = {
  getAllocationPlan: (orderId: string, preferredPartnerId?: string) => {
    const query = preferredPartnerId
      ? `?preferred_partner_id=${encodeURIComponent(preferredPartnerId)}`
      : '';
    return apiRequest<AllocationPlan>(`/admin/orders/${orderId}/allocation-plan${query}`);
  },

  allocateOrder: (
    orderId: string,
    payload: {
      partner_overrides?: Record<string, string>;
      preferred_partner_id?: string | null;
      expires_in_minutes?: number;
    } = {}
  ) =>
    apiRequest<OrderAllocationResult>(`/admin/orders/${orderId}/allocate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listAdminOrderFulfilments: (orderId: string) =>
    apiRequest<Fulfilment[]>(`/admin/orders/${orderId}/fulfilments`),

  listCustomerOrderFulfilments: (orderId: string) =>
    apiRequest<Fulfilment[]>(`/orders/${orderId}/fulfilments`),

  listPackageCandidates: (fulfilmentId: string) =>
    apiRequest<PartnerCandidate[]>(`/admin/fulfilments/${fulfilmentId}/candidates`),

  reassignPartner: (
    fulfilmentId: string,
    payload: { partner_pharmacy_id: string; expires_in_minutes?: number }
  ) =>
    apiRequest<Fulfilment>(`/admin/fulfilments/${fulfilmentId}/reassign-partner`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  advanceHubPackage: (
    fulfilmentId: string,
    payload: { target_status: 'PREPARING' | 'READY_FOR_PICKUP'; notes?: string }
  ) =>
    apiRequest<Fulfilment>(`/admin/fulfilments/${fulfilmentId}/hub-advance`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
