import { apiRequest } from './client';
import { ProcurementRequest } from '../types/partner';

export const procurementApi = {
  createManualRequest: (payload: {
    order_id: string;
    partner_pharmacy_id: string;
    items: { order_item_id: string; requested_qty: number }[];
    remarks?: string;
    expires_in_minutes?: number;
  }) =>
    apiRequest<ProcurementRequest>('/admin/procurement/requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
