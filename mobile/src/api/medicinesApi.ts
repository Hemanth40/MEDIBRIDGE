import { apiRequest, appendMultipartFile } from './client';
import {
  Category,
  Medicine,
  MedicineListResponse,
  MedicineSuggestion,
} from '../types/commerce';

export interface MedicineSearchParams {
  q?: string;
  category_id?: string;
  dosage_form?: string;
  strength?: string;
  rx_required?: boolean;
  page?: number;
  limit?: number;
}

export interface CreateMedicinePayload {
  category_id: string;
  sku: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  dosage_form: string;
  pack_size: string;
  manufacturer: string;
  description?: string;
  mrp: string;
  selling_price: string;
  rx_required: boolean;
  schedule_class: 'OTC' | 'H' | 'H1' | 'X';
  ingredients: {
    ingredient_name: string;
    strength_value: string;
    is_primary: boolean;
  }[];
  images?: {
    image_url: string;
    alt_text?: string;
    is_primary: boolean;
    sort_order: number;
  }[];
}

export interface UpdateMedicinePayload {
  category_id?: string;
  brand_name?: string;
  generic_name?: string;
  strength?: string;
  dosage_form?: string;
  pack_size?: string;
  manufacturer?: string;
  description?: string;
  storage_instructions?: string;
  mrp?: string;
  selling_price?: string;
  rx_required?: boolean;
  schedule_class?: 'OTC' | 'H' | 'H1' | 'X';
  is_active?: boolean;
  images?: {
    image_url: string;
    alt_text?: string;
    is_primary: boolean;
    sort_order: number;
  }[];
}

export const medicinesApi = {
  listCategories: () => apiRequest<Category[]>('/categories', { skipAuth: true }),

  createCategory: (payload: {
    name: string;
    slug: string;
    description?: string;
    icon_name?: string;
    sort_order?: number;
  }) =>
    apiRequest<Category>('/admin/categories', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateCategory: (
    categoryId: string,
    payload: {
      name?: string;
      description?: string;
      icon_name?: string;
      sort_order?: number;
      is_active?: boolean;
    }
  ) =>
    apiRequest<Category>(`/admin/categories/${categoryId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  searchMedicines: (params: MedicineSearchParams = {}) => {
    const query = new URLSearchParams();
    if (params.q?.trim()) query.set('q', params.q.trim());
    if (params.category_id) query.set('category_id', params.category_id);
    if (params.dosage_form) query.set('dosage_form', params.dosage_form);
    if (params.strength?.trim()) query.set('strength', params.strength.trim());
    if (params.rx_required !== undefined) {
      query.set('rx_required', String(params.rx_required));
    }
    if (params.page) query.set('page', String(params.page));
    if (params.limit) query.set('limit', String(params.limit));
    const qs = query.toString();
    return apiRequest<MedicineListResponse>(`/medicines${qs ? `?${qs}` : ''}`, {
      skipAuth: true,
    });
  },

  suggestMedicines: (q: string) =>
    apiRequest<MedicineSuggestion[]>(
      `/medicines/suggestions?q=${encodeURIComponent(q)}`,
      { skipAuth: true }
    ),

  getMedicine: (id: string) =>
    apiRequest<Medicine>(`/medicines/${id}`, { skipAuth: true }),

  createMedicine: (payload: CreateMedicinePayload) =>
    apiRequest<Medicine>('/admin/medicines', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateMedicine: (medicineId: string, payload: UpdateMedicinePayload) =>
    apiRequest<Medicine>(`/admin/medicines/${medicineId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  uploadMedicineImage: async (file: { uri: string; name: string; type: string }) =>
    apiRequest<{ image_url: string; filename: string }>(
      '/admin/medicines/upload-image',
      {
        method: 'POST',
        body: await buildMedicineImageFormData(file),
      }
    ),
};

export async function buildMedicineImageFormData(file: {
  uri: string;
  name: string;
  type: string;
}): Promise<FormData> {
  const form = new FormData();
  await appendMultipartFile(form, 'file', file);
  return form;
}
