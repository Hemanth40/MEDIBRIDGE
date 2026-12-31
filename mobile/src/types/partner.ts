export interface PartnerDashboard {
  partner_id: string;
  pharmacy_name: string;
  verification_status: string;
  operating_status: 'OPEN' | 'BUSY' | 'CLOSED';
  incoming_requests: number;
  accepted_requests: number;
  pending_preparation: number;
  completed_handovers: number;
  inventory_batches: number;
  total_available_units: number;
}

export interface PartnerInventoryItem {
  id: string;
  partner_pharmacy_id: string;
  location_id: string;
  medicine_id: string;
  sku: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  batch_id: string;
  batch_number: string;
  expiry_date: string;
  is_recalled: boolean;
  is_expired: boolean;
  total_quantity: number;
  reserved_quantity: number;
  available_quantity: number;
  partner_price: string;
  is_available: boolean;
  updated_at: string;
}

export interface ProcurementItem {
  id: string;
  order_item_id: string;
  medicine_id: string;
  medicine_name: string;
  strength: string;
  requested_qty: number;
  confirmed_qty: number | null;
  confirmed_unit_price: string | null;
}

export interface ProcurementEvent {
  id: string;
  event_type: string;
  actor_user_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ProcurementRequest {
  id: string;
  request_code: string;
  fulfilment_id: string;
  order_id: string;
  partner_pharmacy_id: string;
  partner_pharmacy_name: string | null;
  fulfilment_status: string;
  has_authorized_delivery: boolean;
  status: string;
  expires_at: string;
  partner_remarks: string | null;
  responded_at: string | null;
  items: ProcurementItem[];
  events: ProcurementEvent[];
  created_at: string;
  updated_at: string;
}
