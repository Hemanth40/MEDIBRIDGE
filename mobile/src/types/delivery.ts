export interface DeliveryPartnerProfile {
  id: string;
  user_id: string;
  full_name: string | null;
  phone: string | null;
  vehicle_type: string;
  vehicle_registration: string;
  driving_license_number: string;
  verification_status: 'PENDING' | 'APPROVED' | 'SUSPENDED' | 'REJECTED' | string;
  availability_status: 'ONLINE' | 'OFFLINE' | string;
  current_latitude: string | null;
  current_longitude: string | null;
  last_location_at: string | null;
  verified_at: string | null;
  created_at: string;
}

export interface DeliveryEvent {
  id: string;
  event_type: string;
  actor_user_id: string | null;
  latitude: string | null;
  longitude: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface DeliverySummary {
  id: string;
  delivery_code: string;
  fulfilment_id: string;
  order_id: string;
  order_number: string;
  package_code: string;
  fulfilment_status: string;
  delivery_partner_id: string | null;
  driver_name: string | null;
  driver_phone: string | null;
  driver_vehicle: string | null;
  pickup_type: 'HUB' | 'PARTNER' | string;
  pickup_location_id: string;
  pickup_name: string;
  pickup_address: string;
  handover_mode: 'DOORSTEP' | 'MEET_AT_LOCATION' | string;
  pickup_latitude: string;
  pickup_longitude: string;
  drop_latitude: string;
  drop_longitude: string;
  drop_label: string;
  meet_landmark: string | null;
  status: string;
  estimated_distance_m: number | null;
  estimated_duration_s: number | null;
  last_known_latitude: string | null;
  last_known_longitude: string | null;
  last_location_at: string | null;
  location_stale: boolean;
  assigned_at: string | null;
  picked_up_at: string | null;
  delivered_at: string | null;
  pod_verified: boolean;
  pod_attempts_used: number;
  pod_max_attempts: number;
  pod_expires_at?: string | null;
  pod_locked_until: string | null;
  active_assignment_id: string | null;
  active_assignment_status: string | null;
  events: DeliveryEvent[];
  created_at: string;
  updated_at: string;
}

export interface DeliveryRoute {
  delivery_id: string;
  route_source: 'osrm' | 'estimated_fallback' | string;
  distance_m: number;
  duration_s: number;
  pickup_latitude: string;
  pickup_longitude: string;
  drop_latitude: string;
  drop_longitude: string;
  last_known_latitude: string | null;
  last_known_longitude: string | null;
  last_location_at: string | null;
  geometry_coordinates: [number, number][];
}

export interface PodOtpInfo {
  delivery_id: string;
  fulfilment_id: string;
  otp: string;
  expires_at: string;
  attempts_used: number;
  max_attempts: number;
  locked_until: string | null;
  verified_at: string | null;
}

export interface DeliveryDashboard {
  driver: DeliveryPartnerProfile;
  active_delivery: DeliverySummary | null;
  offered_assignments: DeliverySummary[];
  completed_count: number;
  estimated_earnings: string;
}

export interface LocationPingPayload {
  latitude: number | string;
  longitude: number | string;
  heading?: number | null;
  speed_mps?: number | null;
  accuracy_m?: number | null;
}
