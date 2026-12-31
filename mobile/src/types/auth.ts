export type RoleCode =
  | 'CUSTOMER'
  | 'ADMIN_PHARMACIST'
  | 'PARTNER_PHARMACY'
  | 'DELIVERY_PARTNER';

export interface UserSummary {
  id: string;
  email: string;
  phone: string;
  full_name: string;
  roles: RoleCode[];
  active_role: RoleCode;
  is_active: boolean;
  is_verified: boolean;
  role_verification_status: string | null;
  last_login_at: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
}

export interface CustomerProfile {
  id: string;
  user_id: string;
  email: string;
  phone: string;
  full_name: string;
  date_of_birth: string | null;
  blood_group: string | null;
  allergies_notes: string | null;
  preferred_theme: 'dark' | 'light';
  updated_at: string;
}

export interface CustomerAddress {
  id: string;
  customer_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  address_line1: string;
  address_line2: string | null;
  landmark: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  latitude: string | null;
  longitude: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface PartnerProfile {
  id: string;
  owner_user_id: string;
  pharmacy_name: string;
  legal_entity_name: string;
  drug_license_number: string;
  gst_number: string | null;
  contact_phone: string;
  contact_email: string;
  address_line1: string;
  city: string;
  state: string;
  postal_code: string;
  latitude: string;
  longitude: string;
  verification_status: string;
  operating_status: string;
  verified_at: string | null;
  rejection_reason: string | null;
  created_at: string;
}

export interface PharmacistProfile {
  id: string;
  user_id: string;
  registration_number: string;
  licensing_authority: string;
  qualification: string | null;
  is_authorized_reviewer: boolean;
  verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DeliveryPartnerProfile {
  id: string;
  user_id: string;
  full_name?: string | null;
  phone?: string | null;
  vehicle_type: string;
  vehicle_registration: string;
  driving_license_number: string;
  verification_status: string;
  availability_status: string;
  current_latitude: string | null;
  current_longitude: string | null;
  last_location_at: string | null;
  verified_at: string | null;
  created_at: string;
}

export interface AdminCustomerSummary {
  id: string;
  customer_profile_id: string | null;
  full_name: string;
  email: string;
  phone: string;
  is_active: boolean;
  is_verified: boolean;
  default_city: string | null;
  default_address_line: string | null;
  default_postal_code: string | null;
  address_count: number;
  order_count: number;
  last_login_at: string | null;
  created_at: string;
}
