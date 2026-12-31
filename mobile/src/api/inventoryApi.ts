import { apiRequest } from './client';
import {
  HubInventoryItem,
  InventoryAlertsResponse,
  InventoryMovement,
} from '../types/inventory';

export const inventoryApi = {
  listHubInventory: (medicineId?: string) =>
    apiRequest<HubInventoryItem[]>(
      medicineId
        ? `/admin/inventory/hub?medicine_id=${encodeURIComponent(medicineId)}`
        : '/admin/inventory/hub'
    ),

  stockIn: (payload: {
    medicine_id: string;
    batch_number: string;
    expiry_date: string;
    quantity: number;
    unit_cost: string;
    reorder_threshold?: number;
    notes?: string;
  }) =>
    apiRequest<HubInventoryItem>('/admin/inventory/hub/stock-in', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  adjustStock: (payload: {
    hub_inventory_id: string;
    movement_type: 'ADJUST' | 'EXPIRE_WRITEOFF' | 'RETURN';
    quantity_delta: number;
    notes: string;
  }) =>
    apiRequest<HubInventoryItem>('/admin/inventory/hub/adjust', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  setBatchRecall: (batchId: string, isRecalled: boolean, reason: string) =>
    apiRequest<{ batch_id: string; is_recalled: boolean }>(
      `/admin/inventory/batches/${batchId}/recall`,
      {
        method: 'POST',
        body: JSON.stringify({ is_recalled: isRecalled, reason }),
      }
    ),

  listMovements: (limit = 50) =>
    apiRequest<InventoryMovement[]>(`/admin/inventory/movements?limit=${limit}`),

  getAlerts: (expiringDays = 30) =>
    apiRequest<InventoryAlertsResponse>(
      `/admin/inventory/alerts?expiring_days=${expiringDays}`
    ),
};
