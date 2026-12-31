import { apiRequest } from './client';
import {
  DeliveryDashboard,
  DeliveryPartnerProfile,
  DeliveryRoute,
  DeliverySummary,
  LocationPingPayload,
  PodOtpInfo,
} from '../types/delivery';

export const deliveryApi = {
  getProfile: () => apiRequest<DeliveryPartnerProfile>('/delivery/profile'),

  getDashboard: () => apiRequest<DeliveryDashboard>('/delivery/dashboard'),

  updateAvailability: (availability_status: 'ONLINE' | 'OFFLINE') =>
    apiRequest<DeliveryPartnerProfile>('/delivery/availability', {
      method: 'PATCH',
      body: JSON.stringify({ availability_status }),
    }),

  listMyDeliveries: () => apiRequest<DeliverySummary[]>('/delivery/deliveries'),

  getDeliveryDetail: (deliveryId: string) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}`),

  getDeliveryRoute: (deliveryId: string) =>
    apiRequest<DeliveryRoute>(`/delivery/deliveries/${deliveryId}/route`),

  acceptAssignment: (assignmentId: string) =>
    apiRequest<DeliverySummary>(`/delivery/assignments/${assignmentId}/accept`, {
      method: 'POST',
    }),

  rejectAssignment: (assignmentId: string, reason: string) =>
    apiRequest<DeliverySummary>(`/delivery/assignments/${assignmentId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  arrivedPickup: (deliveryId: string) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/arrived-pickup`, {
      method: 'POST',
    }),

  confirmPickup: (deliveryId: string) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/confirm-pickup`, {
      method: 'POST',
    }),

  startTransit: (deliveryId: string) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/start-transit`, {
      method: 'POST',
    }),

  sendLocationPing: (deliveryId: string, payload: LocationPingPayload) =>
    apiRequest<{
      delivery_id: string;
      latitude: string;
      longitude: string;
      last_location_at: string;
      persisted_breadcrumb: boolean;
      tracking_active: boolean;
    }>(`/delivery/deliveries/${deliveryId}/location`, {
      method: 'POST',
      body: JSON.stringify({
        latitude: String(payload.latitude),
        longitude: String(payload.longitude),
        heading: payload.heading != null ? String(payload.heading) : null,
        speed_mps: payload.speed_mps != null ? String(payload.speed_mps) : null,
        accuracy_m: payload.accuracy_m != null ? String(payload.accuracy_m) : null,
      }),
    }),

  arrivedCustomer: (deliveryId: string) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/arrived-customer`, {
      method: 'POST',
    }),

  verifyPod: (
    deliveryId: string,
    payload: { otp: string; receiver_name?: string; signature_base64?: string }
  ) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/verify-pod`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  failDelivery: (
    deliveryId: string,
    payload: { reason: string; return_to_source?: boolean }
  ) =>
    apiRequest<DeliverySummary>(`/delivery/deliveries/${deliveryId}/fail`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listOrderDeliveries: (orderId: string) =>
    apiRequest<DeliverySummary[]>(`/orders/${orderId}/deliveries`),

  getPackagePodOtp: (orderId: string, fulfilmentId: string) =>
    apiRequest<PodOtpInfo>(
      `/orders/${orderId}/packages/${fulfilmentId}/pod-otp`
    ),

  regeneratePackagePodOtp: (orderId: string, fulfilmentId: string) =>
    apiRequest<PodOtpInfo>(
      `/orders/${orderId}/packages/${fulfilmentId}/pod-otp/regenerate`,
      { method: 'POST' }
    ),

  assignDeliveryPartner: (fulfilmentId: string, delivery_partner_id: string) =>
    apiRequest<DeliverySummary>(`/admin/deliveries/${fulfilmentId}/assign`, {
      method: 'POST',
      body: JSON.stringify({ delivery_partner_id }),
    }),

  listAdminDeliveries: () => apiRequest<DeliverySummary[]>('/admin/deliveries'),
};
