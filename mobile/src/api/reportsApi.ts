import { apiRequest } from './client';
import { AdminReportsSummary } from '../types/phase8';

export const reportsApi = {
  getAdminSummary: () => apiRequest<AdminReportsSummary>('/admin/reports/summary'),
};
