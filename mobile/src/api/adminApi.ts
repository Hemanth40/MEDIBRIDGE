import { apiRequest } from './client';
import {
  AdminCustomerSummary,
  DeliveryPartnerProfile,
  PartnerProfile,
} from '../types/auth';

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  actor_role: string | null;
  actor_name?: string | null;
  actor_email?: string | null;
  summary?: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  before_state?: Record<string, unknown> | null;
  after_state?: Record<string, unknown> | null;
  ip_address?: string | null;
  request_id?: string | null;
  created_at: string;
}

export const adminApi = {
  listPartners: (verificationStatus?: string) =>
    apiRequest<PartnerProfile[]>(
      verificationStatus
        ? `/admin/partners?verification_status=${encodeURIComponent(verificationStatus)}`
        : '/admin/partners'
    ),

  verifyPartner: (
    partnerId: string,
    payload: { decision: 'APPROVED' | 'SUSPENDED' | 'REJECTED'; reason?: string }
  ) =>
    apiRequest<PartnerProfile>(`/admin/partners/${partnerId}/verify`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listDeliveryPartners: (verificationStatus?: string) =>
    apiRequest<DeliveryPartnerProfile[]>(
      verificationStatus
        ? `/admin/delivery-partners?verification_status=${encodeURIComponent(verificationStatus)}`
        : '/admin/delivery-partners'
    ),

  verifyDeliveryPartner: (
    driverId: string,
    decision: 'APPROVED' | 'SUSPENDED' | 'REJECTED'
  ) =>
    apiRequest<DeliveryPartnerProfile>(`/admin/delivery-partners/${driverId}/verify`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    }),

  listCustomers: () => apiRequest<AdminCustomerSummary[]>('/admin/customers'),

  updateCustomerStatus: (
    userId: string,
    payload: { is_active: boolean; reason?: string }
  ) =>
    apiRequest<AdminCustomerSummary>(`/admin/customers/${userId}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  listAuditLogs: (
    limit = 20,
    options?: { role?: string; exclude_logins?: boolean }
  ) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (options?.role) params.set('role', options.role);
    if (options?.exclude_logins) params.set('exclude_logins', 'true');
    return apiRequest<AuditLogItem[]>(`/admin/audit-logs?${params.toString()}`);
  },
};
