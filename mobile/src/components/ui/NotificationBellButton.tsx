import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import { Bell } from 'lucide-react-native';
import { notificationsApi } from '../../api/notificationsApi';
import { useAuthStore } from '../../store/authStore';
import { useTheme } from '../../theme/ThemeContext';
import { IconButton } from './PrimaryButton';

export function NotificationBellButton() {
  const { palette } = useTheme();
  const accessToken = useAuthStore((s) => s.accessToken);

  const feedQuery = useQuery({
    queryKey: ['notifications', 'badge'],
    queryFn: () => notificationsApi.listMine(30),
    enabled: Boolean(accessToken),
    refetchInterval: 45_000,
  });

  const unread = feedQuery.data?.unread_count ?? 0;

  return (
    <IconButton
      icon={<Bell size={17} color={palette.textPrimary} strokeWidth={2} />}
      variant="glass"
      size="md"
      badge={unread > 9 ? '9+' : unread > 0 ? unread : undefined}
      onPress={() => router.push('/notifications')}
      accessibilityLabel={
        unread > 0 ? `Notifications (${unread} unread)` : 'Notifications'
      }
    />
  );
}
