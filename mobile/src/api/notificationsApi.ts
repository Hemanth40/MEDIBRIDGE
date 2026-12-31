import { apiRequest } from './client';
import { NotificationFeed, NotificationItem } from '../types/phase8';

export const notificationsApi = {
  listMine: (limit = 50) =>
    apiRequest<NotificationFeed>(`/notifications?limit=${limit}`),

  markRead: (notificationId: string) =>
    apiRequest<NotificationItem>(`/notifications/${notificationId}/read`, {
      method: 'POST',
    }),

  markAllRead: () =>
    apiRequest<{ marked_read: number }>('/notifications/read-all', {
      method: 'POST',
    }),
};
