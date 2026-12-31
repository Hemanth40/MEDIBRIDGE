import { ImageURISource } from 'react-native';
import { API_BASE_URL } from '../api/client';
import { MedicineImage } from '../types/commerce';
import { StatusTone } from '../components/ui/StatusPill';

export function formatINR(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '₹0.00';
  const num = typeof value === 'number' ? value : Number.parseFloat(String(value));
  if (Number.isNaN(num)) return `₹${value}`;
  return `₹${num.toFixed(2)}`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function getPrimaryMedicineImage(
  images?: MedicineImage[] | null,
  fallbackUrl?: string | null
): string | null {
  if (images && images.length > 0) {
    const sorted = [...images].sort((a, b) => {
      if (a.is_primary !== b.is_primary) return a.is_primary ? -1 : 1;
      return a.sort_order - b.sort_order;
    });
    const url = sorted[0]?.image_url?.trim();
    if (url) return url;
  }
  const fb = fallbackUrl?.trim();
  return fb || null;
}

export function resolveMediaSource(url?: string | null): ImageURISource | null {
  const trimmed = url?.trim();
  if (!trimmed) return null;
  const origin = API_BASE_URL.replace(/\/api\/v1$/i, '');
  if (trimmed.startsWith('/api/')) {
    return {
      uri: `${origin}${trimmed}`,
      headers: { 'ngrok-skip-browser-warning': 'true' },
    };
  }
  if (origin && trimmed.startsWith(origin)) {
    return {
      uri: trimmed,
      headers: { 'ngrok-skip-browser-warning': 'true' },
    };
  }
  return { uri: trimmed };
}

const TONE_MAP: Record<string, StatusTone> = {
  // Positive / Terminal Success
  APPROVED: 'success',
  COMPLETED: 'success',
  DELIVERED: 'success',
  CAPTURED: 'success',
  PAID: 'success',
  SETTLED: 'success',
  OPEN: 'success',
  ONLINE: 'success',
  PICKED_UP: 'info',
  IN_TRANSIT: 'info',
  OUT_FOR_DELIVERY: 'info',
  STOCK_RESERVED: 'info',
  READY_FOR_PICKUP: 'info',
  PREPARING: 'info',
  ACCEPTED: 'info',
  PROCESSING: 'info',
  EXTRACTED: 'info',
  ARRIVED_AT_PICKUP: 'info',
  ARRIVED_AT_CUSTOMER: 'info',
  // Attention / Review Needed
  PENDING: 'warning',
  PENDING_REVIEW: 'warning',
  AWAITING_PHARMACIST: 'warning',
  NEEDS_REVIEW: 'warning',
  CLARIFICATION_REQUIRED: 'warning',
  AWAITING_PARTNER_CONFIRMATION: 'warning',
  AWAITING_POD: 'warning',
  PARTIALLY_FULFILLED: 'warning',
  SENT_TO_PARTNER: 'warning',
  ASSIGNED: 'warning',
  BUSY: 'warning',
  UPLOADED: 'warning',
  STOCK_CHECK: 'warning',
  REFUND_PENDING: 'warning',
  // Negative / Halted
  REJECTED: 'danger',
  FAILED: 'danger',
  CANCELLED: 'danger',
  SUSPENDED: 'danger',
  EXPIRED: 'danger',
  RETURNED: 'danger',
  REFUNDED: 'neutral',
  OFFLINE: 'neutral',
  CLOSED: 'neutral',
  CREATED: 'neutral',
};

export function getStatusTone(status: string | null | undefined): StatusTone {
  if (!status) return 'neutral';
  return TONE_MAP[status.toUpperCase()] ?? 'neutral';
}

export function humanizeStatus(status: string | null | undefined): string {
  if (!status) return 'Unknown';
  return status.replace(/_/g, ' ');
}
