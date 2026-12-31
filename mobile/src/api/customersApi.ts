import { apiRequest } from './client';
import { CustomerAddress, CustomerProfile } from '../types/auth';

export interface AddressInput {
  label: string;
  recipient_name: string;
  recipient_phone: string;
  address_line1: string;
  address_line2?: string | null;
  landmark?: string | null;
  city: string;
  state: string;
  postal_code: string;
  country?: string;
  latitude?: string | null;
  longitude?: string | null;
  is_default?: boolean;
}

export const customersApi = {
  getProfile: () => apiRequest<CustomerProfile>('/customers/me/profile'),

  updateProfile: (payload: {
    full_name?: string;
    date_of_birth?: string | null;
    blood_group?: string | null;
    allergies_notes?: string | null;
    preferred_theme?: 'dark' | 'light';
  }) =>
    apiRequest<CustomerProfile>('/customers/me/profile', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  listAddresses: () => apiRequest<CustomerAddress[]>('/customers/me/addresses'),

  createAddress: (payload: AddressInput) =>
    apiRequest<CustomerAddress>('/customers/me/addresses', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateAddress: (addressId: string, payload: Partial<AddressInput>) =>
    apiRequest<CustomerAddress>(`/customers/me/addresses/${addressId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  setDefaultAddress: (addressId: string) =>
    apiRequest<CustomerAddress>(`/customers/me/addresses/${addressId}/default`, {
      method: 'POST',
    }),

  deleteAddress: (addressId: string) =>
    apiRequest<void>(`/customers/me/addresses/${addressId}`, {
      method: 'DELETE',
    }),
};
