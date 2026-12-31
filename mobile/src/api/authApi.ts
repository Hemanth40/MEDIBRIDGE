import { apiRequest } from './client';
import {
  AuthTokenResponse,
  DeliveryPartnerProfile,
  PartnerProfile,
  PharmacistProfile,
  RoleCode,
  UserSummary,
} from '../types/auth';

export interface RegisterPayload {
  email: string;
  phone: string;
  full_name: string;
  password: string;
  role: Exclude<RoleCode, 'ADMIN_PHARMACIST'>;
  device_info?: string;
  partner_details?: {
    pharmacy_name: string;
    legal_entity_name: string;
    drug_license_number: string;
    gst_number?: string;
    address_line1: string;
    city: string;
    state: string;
    postal_code: string;
    latitude: string;
    longitude: string;
  };
  delivery_details?: {
    vehicle_type: 'BIKE' | 'SCOOTER' | 'EV' | 'CAR';
    vehicle_registration: string;
    driving_license_number: string;
  };
}

export const authApi = {
  register: (payload: RegisterPayload) =>
    apiRequest<AuthTokenResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuth: true,
    }),

  login: (payload: { identifier: string; password: string; device_info?: string }) =>
    apiRequest<AuthTokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuth: true,
    }),

  logout: (payload: { refresh_token?: string | null; revoke_all_sessions?: boolean }) =>
    apiRequest<{ message: string }>('/auth/logout', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  forgotPassword: (email: string) =>
    apiRequest<{ message: string; dev_reset_token?: string | null }>(
      '/auth/forgot-password',
      {
        method: 'POST',
        body: JSON.stringify({ email }),
        skipAuth: true,
      }
    ),

  resetPassword: (payload: { token: string; new_password: string }) =>
    apiRequest<{ message: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuth: true,
    }),

  getMe: () => apiRequest<UserSummary>('/auth/me'),

  getPartnerProfile: () => apiRequest<PartnerProfile>('/partner/profile'),

  getDeliveryProfile: () => apiRequest<DeliveryPartnerProfile>('/delivery/profile'),

  getPharmacistProfile: () =>
    apiRequest<PharmacistProfile | null>('/admin/pharmacist-profile'),

  upsertPharmacistProfile: (payload: {
    registration_number: string;
    licensing_authority: string;
    qualification?: string;
  }) =>
    apiRequest<PharmacistProfile>('/admin/pharmacist-profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
};
