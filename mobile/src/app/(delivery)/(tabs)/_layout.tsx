import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import { History, Map, Navigation, User } from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { useRoleTabBarScreenOptions } from '../../../components/navigation/RoleShell';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';

export default function DeliveryTabsLayout() {
  const { palette } = useTheme();
  const { user, accessToken } = useAuthStore();
  const screenOptions = useRoleTabBarScreenOptions();

  const dashQuery = useQuery({
    queryKey: ['delivery', 'dashboard'],
    queryFn: deliveryApi.getDashboard,
    enabled: Boolean(accessToken && user?.active_role === 'DELIVERY_PARTNER'),
  });

  const offerCount = dashQuery.data?.offered_assignments?.length ?? 0;

  return (
    <Tabs screenOptions={screenOptions}>
      <Tabs.Screen
        name="home"
        options={{
          title: 'Route Map',
          tabBarIcon: ({ color, size }) => <Map size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="assignments"
        options={{
          title: 'Tasks',
          tabBarBadge: offerCount > 0 ? offerCount : undefined,
          tabBarBadgeStyle: {
            backgroundColor: palette.accentPrimary,
            color: palette.accentPrimaryText,
            fontSize: 10,
            fontWeight: '700',
          },
          tabBarIcon: ({ color, size }) => <Navigation size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="history"
        options={{
          title: 'History',
          tabBarIcon: ({ color, size }) => <History size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Profile',
          tabBarIcon: ({ color, size }) => <User size={size} color={color} />,
        }}
      />
    </Tabs>
  );
}
