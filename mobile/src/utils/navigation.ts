import { router, useNavigation } from 'expo-router';
import { getHomeRouteForRole, useAuthStore } from '../store/authStore';

export function useSafeBack(fallbackHref?: string) {
  const navigation = useNavigation();
  const activeRole = useAuthStore((s) => s.user?.active_role);

  return () => {
    if (navigation.canGoBack()) {
      navigation.goBack();
      return;
    }
    const target =
      fallbackHref ??
      (activeRole ? getHomeRouteForRole(activeRole) : '/(auth)/onboarding');
    router.replace(target as never);
  };
}
