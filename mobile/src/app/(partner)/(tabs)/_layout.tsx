import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import { History, Home, Inbox, Package, Store } from 'lucide-react-native';
import { partnerApi } from '../../../api/partnerApi';
import { useRoleTabBarScreenOptions } from '../../../components/navigation/RoleShell';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';

export default function PartnerTabsLayout() {
  const { palette } = useTheme();
  const { user, accessToken } = useAuthStore();
  const screenOptions = useRoleTabBarScreenOptions();

  const reqQuery = useQuery({
    queryKey: ['partner', 'requests', 'SENT_TO_PARTNER'],
    queryFn: () => partnerApi.listRequests('SENT_TO_PARTNER'),
    enabled: Boolean(accessToken && user?.active_role === 'PARTNER_PHARMACY'),
  });

  const incomingCount = reqQuery.data?.length ?? 0;

  return (
    <Tabs screenOptions={screenOptions}>
      <Tabs.Screen
        name="home"
        options={{
          title: 'Home',
          tabBarIcon: ({ color, size }) => <Home size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="inventory"
        options={{
          title: 'Inventory',
          tabBarIcon: ({ color, size }) => <Package size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="requests"
        options={{
          title: 'Requests',
          tabBarBadge: incomingCount > 0 ? incomingCount : undefined,
          tabBarBadgeStyle: {
            backgroundColor: palette.accentPrimary,
            color: palette.accentPrimaryText,
            fontSize: 10,
            fontWeight: '700',
          },
          tabBarIcon: ({ color, size }) => <Inbox size={size} color={color} />,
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
          title: 'Account',
          tabBarIcon: ({ color, size }) => <Store size={size} color={color} />,
        }}
      />
    </Tabs>
  );
}
