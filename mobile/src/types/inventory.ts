export interface HubInventoryItem {
  id: string;
  location_id: string;
  location_code: string;
  medicine_id: string;
  sku: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  batch_id: string;
  batch_number: string;
  manufactured_date: string | null;
  expiry_date: string;
  is_recalled: boolean;
  is_expired: boolean;
  total_quantity: number;
  reserved_quantity: number;
  available_quantity: number;
  reorder_threshold: number;
  unit_cost: string;
  updated_at: string;
}

export interface InventoryMovement {
  id: string;
  source_type: string;
  inventory_location_id: string;
  medicine_id: string;
  batch_id: string;
  movement_type: string;
  quantity_delta: number;
  reserved_delta: number;
  balance_total_after: number;
  balance_reserved_after: number;
  reference_type: string | null;
  reference_id: string | null;
  actor_user_id: string | null;
  notes: string | null;
  created_at: string;
}

export interface LowStockMedicineAlert {
  medicine_id: string;
  sku: string;
  brand_name: string;
  strength: string;
  available_quantity: number;
  reorder_threshold: number;
}

export interface ExpiringBatchAlert {
  hub_inventory_id: string;
  medicine_id: string;
  brand_name: string;
  batch_number: string;
  expiry_date: string;
  days_remaining: number;
  total_quantity: number;
  available_quantity: number;
}

export interface InventoryAlertsResponse {
  low_stock: LowStockMedicineAlert[];
  expiring_soon: ExpiringBatchAlert[];
  expired_with_stock: ExpiringBatchAlert[];
}
