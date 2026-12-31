export interface Category {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  icon_name: string | null;
  sort_order: number;
  is_active: boolean;
}

export interface MedicineIngredient {
  id: string;
  ingredient_name: string;
  strength_value: string;
  is_primary: boolean;
}

export interface MedicineImage {
  id: string;
  image_url: string;
  alt_text: string | null;
  is_primary: boolean;
  sort_order: number;
}

export interface Medicine {
  id: string;
  category_id: string;
  category_name: string | null;
  sku: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  dosage_form: string;
  pack_size: string;
  manufacturer: string;
  description: string | null;
  storage_instructions: string | null;
  mrp: string;
  selling_price: string;
  rx_required: boolean;
  schedule_class: string;
  is_active: boolean;
  hub_available_quantity: number;
  in_stock: boolean;
  availability_status: string;
  ingredients: MedicineIngredient[];
  images: MedicineImage[];
  created_at: string;
  updated_at: string;
}

export interface MedicineListResponse {
  items: Medicine[];
  total: number;
  page: number;
  limit: number;
}

export interface MedicineSuggestion {
  id: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  dosage_form: string;
  rx_required: boolean;
  selling_price: string;
}

export interface CartItem {
  id: string;
  medicine_id: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  dosage_form: string;
  pack_size: string;
  rx_required: boolean;
  unit_price: string;
  quantity: number;
  line_total: string;
  image_url: string | null;
}

export interface Cart {
  id: string;
  items: CartItem[];
  item_count: number;
  requires_prescription: boolean;
  subtotal_amount: string;
  delivery_fee: string;
  total_amount: string;
  free_delivery_threshold: string;
}

export interface OrderItem {
  id: string;
  medicine_id: string;
  medicine_name_snapshot: string;
  strength_snapshot: string;
  dosage_form_snapshot: string;
  rx_required_snapshot: boolean;
  unit_price: string;
  quantity: number;
  line_total: string;
}

export interface FulfilmentItem {
  id: string;
  order_item_id: string;
  medicine_id: string;
  medicine_name: string;
  strength: string;
  batch_id: string | null;
  quantity: number;
  unit_price: string;
}

export interface FulfilmentProcurementSummary {
  id: string;
  request_code: string;
  partner_pharmacy_id: string;
  partner_pharmacy_name: string | null;
  status: string;
  expires_at: string;
  partner_remarks: string | null;
  responded_at: string | null;
}

export interface Fulfilment {
  id: string;
  package_code: string;
  order_id: string;
  source_type: 'HUB' | 'PARTNER';
  inventory_location_id: string;
  location_name: string;
  partner_pharmacy_id: string | null;
  partner_pharmacy_name: string | null;
  status: string;
  package_subtotal: string;
  authorized_delivery_id: string | null;
  failure_reason: string | null;
  items: FulfilmentItem[];
  procurement_requests: FulfilmentProcurementSummary[];
  created_at: string;
  updated_at: string;
}

export interface PartnerCandidateItemQuote {
  order_item_id: string;
  medicine_id: string;
  medicine_name: string;
  needed_qty: number;
  available_qty: number;
  unit_price: string;
  nearest_expiry: string;
}

export interface PartnerCandidate {
  partner_pharmacy_id: string;
  pharmacy_name: string;
  city: string;
  verification_status: string;
  operating_status: string;
  distance_km: string | null;
  covers_all_needed_items: boolean;
  covered_item_count: number;
  total_needed_items: number;
  estimated_subtotal: string;
  already_rejected_for_order: boolean;
  score: string;
  item_quotes: PartnerCandidateItemQuote[];
}

export interface AllocationLinePlan {
  order_item_id: string;
  medicine_id: string;
  medicine_name: string;
  strength: string;
  requested_qty: number;
  hub_available_qty: number;
  hub_allocated_qty: number;
  partner_needed_qty: number;
  recommended_partner_id: string | null;
  recommended_partner_name: string | null;
  uncovered_qty: number;
  eligible_partners: PartnerCandidate[];
}

export interface AllocationPlan {
  order_id: string;
  order_number: string;
  order_status: string;
  requires_prescription: boolean;
  prescription_approved: boolean;
  can_auto_allocate: boolean;
  needs_intervention: boolean;
  intervention_reason: string | null;
  lines: AllocationLinePlan[];
  candidate_partners: PartnerCandidate[];
}

export interface OrderAllocationResult {
  order_id: string;
  order_number: string;
  order_status: string;
  allocated: boolean;
  needs_intervention: boolean;
  intervention_reason: string | null;
  packages: Fulfilment[];
  procurement_requests_created: string[];
  plan: AllocationPlan;
}

export interface Order {
  id: string;
  order_number: string;
  customer_id: string;
  delivery_address_id: string;
  prescription_id: string | null;
  handover_mode: 'DOORSTEP' | 'MEET_AT_LOCATION';
  meet_latitude: string | null;
  meet_longitude: string | null;
  meet_landmark: string | null;
  status: string;
  requires_prescription: boolean;
  payment_method: 'COD' | 'SIMULATED' | 'GATEWAY';
  payment_status: string;
  subtotal_amount: string;
  delivery_fee: string;
  discount_amount: string;
  total_amount: string;
  needs_intervention?: boolean;
  intervention_reason?: string | null;
  cancellation_reason: string | null;
  items: OrderItem[];
  fulfilments?: Fulfilment[];
  created_at: string;
  updated_at: string;
}
