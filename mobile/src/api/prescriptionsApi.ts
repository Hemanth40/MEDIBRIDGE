import { API_BASE_URL, apiRequest, appendMultipartFile } from './client';
import { Order } from '../types/commerce';
import {
  PharmacistItemCorrection,
  Prescription,
} from '../types/prescriptions';

export interface UploadPrescriptionFile {
  uri: string;
  name: string;
  type: string;
}

async function buildPrescriptionFormData(
  file: UploadPrescriptionFile,
  customerNotes?: string
): Promise<FormData> {
  const form = new FormData();
  await appendMultipartFile(form, 'file', file);
  if (customerNotes?.trim()) {
    form.append('customer_notes', customerNotes.trim());
  }
  return form;
}

export const prescriptionsApi = {
  upload: async (file: UploadPrescriptionFile, customerNotes?: string) =>
    apiRequest<Prescription>('/prescriptions/upload', {
      method: 'POST',
      body: await buildPrescriptionFormData(file, customerNotes),
    }),

  replace: async (
    prescriptionId: string,
    file: UploadPrescriptionFile,
    customerNotes?: string
  ) =>
    apiRequest<Prescription>(`/prescriptions/${prescriptionId}/replace`, {
      method: 'POST',
      body: await buildPrescriptionFormData(file, customerNotes),
    }),

  listMine: () => apiRequest<Prescription[]>('/prescriptions/mine'),

  getDetail: (prescriptionId: string) =>
    apiRequest<Prescription>(`/prescriptions/${prescriptionId}`),

  getFileUrl: (prescriptionId: string) =>
    `${API_BASE_URL}/prescriptions/${prescriptionId}/file`,

  getPreviewUrl: (prescriptionId: string, page = 1) =>
    `${API_BASE_URL}/prescriptions/${prescriptionId}/preview?page=${page}`,

  attachToOrder: (orderId: string, prescriptionId: string) =>
    apiRequest<Order>(`/orders/${orderId}/attach-prescription`, {
      method: 'POST',
      body: JSON.stringify({ prescription_id: prescriptionId }),
    }),

  listAdminQueue: (status?: string) =>
    apiRequest<Prescription[]>(
      status
        ? `/admin/prescriptions/queue?status=${encodeURIComponent(status)}`
        : '/admin/prescriptions/queue'
    ),

  reviewPrescription: (
    prescriptionId: string,
    payload: {
      decision: 'APPROVED' | 'REJECTED' | 'CLARIFICATION_REQUIRED';
      remarks: string;
      item_corrections?: PharmacistItemCorrection[];
    }
  ) =>
    apiRequest<Prescription>(`/admin/prescriptions/${prescriptionId}/review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
