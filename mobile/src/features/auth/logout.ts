import { QueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { authApi } from '../../api/authApi';
import { stopDeliveryBackgroundTracking } from '../../services/backgroundLocationTask';
import { useAuthStore } from '../../store/authStore';

export async function performLogout(queryClient: QueryClient): Promise<void> {
  const { refreshToken, clearSession } = useAuthStore.getState();
  await stopDeliveryBackgroundTracking().catch(() => {});
  try {
    if (refreshToken) {
      await Promise.race([
        authApi.logout({ refresh_token: refreshToken }),
        new Promise((resolve) => setTimeout(resolve, 3000)),
      ]);
    }
  } catch {
    // Ignore transient network errors when clearing local session.
  }
  queryClient.clear();
  await clearSession();
  router.replace('/(auth)/login');
}
