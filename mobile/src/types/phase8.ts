export interface PaymentTransaction {
  id: string;
  external_event_id: string | null;
  tx_type: string;
  status: string;
  amount: string;
  signature_verified: boolean;
  created_at: string;
}

export interface PaymentRecord {
  id: string;
  order_id: string;
  idempotency_key: string;
  method: string;
  amount: string;
  currency: string;
  status: string;
  gateway_order_ref: string | null;
  transactions: PaymentTransaction[];
  created_at: string;
  updated_at: string;
}

export interface RefundRecord {
  id: string;
  payment_id: string;
  order_id: string;
  order_number: string | null;
  amount: string;
  reason: string;
  status: string;
  external_refund_ref: string | null;
  processed_at: string | null;
  created_at: string;
}

export interface OrderBilling {
  order_id: string;
  order_number: string;
  payment_method: string;
  payment_status: string;
  total_amount: string;
  payments: PaymentRecord[];
  refunds: RefundRecord[];
}

export interface PartnerSettlement {
  id: string;
  partner_pharmacy_id: string;
  partner_pharmacy_name: string | null;
  fulfilment_id: string;
  package_code: string | null;
  order_id: string | null;
  order_number: string | null;
  procurement_request_id: string;
  gross_amount: string;
  commission_amount: string;
  net_payable: string;
  status: 'PENDING' | 'APPROVED' | 'SETTLED' | string;
  settled_at: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  title: string;
  body: string;
  category: string;
  reference_type: string | null;
  reference_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationFeed {
  unread_count: number;
  items: NotificationItem[];
}

export interface AdminReportsSummary {
  orders: {
    total_orders: number;
    pending_review: number;
    awaiting_pharmacist: number;
    approved: number;
    processing: number;
    partially_fulfilled: number;
    out_for_delivery: number;
    completed: number;
    cancelled: number;
    refunded: number;
  };
  revenue: {
    gross_order_value: string;
    captured_revenue: string;
    cod_captured: string;
    online_captured: string;
    refund_pending_amount: string;
    refunded_amount: string;
  };
  top_medicines: {
    medicine_id: string;
    medicine_name: string;
    strength: string;
    units_sold: number;
    revenue: string;
  }[];
  inventory: {
    hub_batches: number;
    hub_total_units: number;
    hub_reserved_units: number;
    hub_available_units: number;
    low_stock_medicines: number;
    expiring_within_30d_batches: number;
    expired_batches_with_stock: number;
  };
  partner_sourcing: {
    total_requests: number;
    accepted_or_reserved: number;
    rejected: number;
    completed: number;
    settlements_gross: string;
    settlements_net_payable: string;
    settlements_settled: string;
  };
  delivery_performance: {
    total_deliveries: number;
    active_deliveries: number;
    delivered_count: number;
    otp_verified_count: number;
    avg_estimated_distance_m: number;
  };
  cancellations: {
    cancelled_or_rejected_orders: number;
    refund_pending_orders: number;
    refunded_orders: number;
    recent_reasons: string[];
  };
}
