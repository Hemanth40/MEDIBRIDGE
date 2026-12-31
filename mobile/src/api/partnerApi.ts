import { apiRequest } from './client';
import { buildMedicineImageFormData, CreateMedicinePayload } from './medicinesApi';
import { PartnerProfile } from '../types/auth';
import { Medicine } from '../types/commerce';
import { InventoryMovement } from '../types/inventory';
import {
  PartnerDashboard,
  PartnerInventoryItem,
  ProcurementRequest,
} from '../types/partner';

export const partnerApi = {
  getProfile: () => apiRequest<PartnerProfile>('/partner/profile'),

  getDashboard: () => apiRequest<PartnerDashboard>('/partner/dashboard'),

  updateOperatingStatus: (operating_status: 'OPEN' | 'BUSY' | 'CLOSED') =>
    apiRequest<PartnerProfile>('/partner/operating-status', {
      method: 'PATCH',
      body: JSON.stringify({ operating_status }),
    }),

  listInventory: () => apiRequest<PartnerInventoryItem[]>('/partner/inventory'),

  listMovements: (limit = 50) =>
    apiRequest<InventoryMovement[]>(`/partner/movements?limit=${limit}`),

  addInventory: (payload: {
    medicine_id: string;
    batch_number: string;
    expiry_date: string;
    quantity: number;
    partner_price: string;
    is_available?: boolean;
  }) =>
    apiRequest<PartnerInventoryItem>('/partner/inventory', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateInventory: (
    pinvId: string,
    payload: {
      total_quantity?: number;
      partner_price?: string;
      is_available?: boolean;
    }
  ) =>
    apiRequest<PartnerInventoryItem>(`/partner/inventory/${pinvId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  createMedicine: (payload: CreateMedicinePayload) =>
    apiRequest<Medicine>('/partner/medicines', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  uploadMedicineImage: async (file: { uri: string; name: string; type: string }) =>
    apiRequest<{ image_url: string; filename: string }>(
      '/partner/medicines/upload-image',
      {
        method: 'POST',
        body: await buildMedicineImageFormData(file),
      }
    ),

  listRequests: (status?: string) =>
    apiRequest<ProcurementRequest[]>(
      status
        ? `/partner/requests?status=${encodeURIComponent(status)}`
        : '/partner/requests'
    ),

  acceptRequest: (
    requestId: string,
    payload: {
      items: {
        procurement_item_id: string;
        confirmed_qty: number;
        confirmed_unit_price: string;
      }[];
      remarks?: string;
    }
  ) =>
    apiRequest<ProcurementRequest>(`/partner/requests/${requestId}/accept`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  rejectRequest: (requestId: string, reason: string) =>
    apiRequest<ProcurementRequest>(`/partner/requests/${requestId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  markPreparing: (requestId: string) =>
    apiRequest<ProcurementRequest>(`/partner/requests/${requestId}/preparing`, {
      method: 'POST',
    }),

  markReadyForPickup: (requestId: string) =>
    apiRequest<ProcurementRequest>(
      `/partner/requests/${requestId}/ready-for-pickup`,
      { method: 'POST' }
    ),

  confirmHandover: (requestId: string) =>
    apiRequest<ProcurementRequest>(`/partner/requests/${requestId}/handover`, {
      method: 'POST',
    }),
};
