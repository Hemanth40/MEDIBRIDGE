import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import {
  Building2,
  ClipboardCheck,
  LayoutDashboard,
  Package,
  UserCheck,
} from 'lucide-react-native';
import { ordersApi } from '../../../api/ordersApi';
import { prescriptionsApi } from '../../../api/prescriptionsApi';
import { useRoleTabBarScreenOptions } from '../../../components/navigation/RoleShell';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';

export default function AdminTabsLayout() {
  const { palette } = useTheme();
  const { user, accessToken } = useAuthStore();
  const screenOptions = useRoleTabBarScreenOptions();
  const enabled = Boolean(accessToken && user?.active_role === 'ADMIN_PHARMACIST');

  const rxQueueQuery = useQuery({
    queryKey: ['admin', 'prescriptions', 'NEEDS_REVIEW'],
    queryFn: () => prescriptionsApi.listAdminQueue('NEEDS_REVIEW'),
    enabled,
  });

  const ordersQuery = useQuery({
    queryKey: ['admin', 'orders'],
    queryFn: () => ordersApi.listAdminOrders(),
    enabled,
  });

  const attentionOrders =
    ordersQuery.data?.filter(
      (o) => o.needs_intervention || o.status === 'PENDING_REVIEW'
    ).length ?? 0;
  const badgeCount = (rxQueueQuery.data?.length ?? 0) + attentionOrders;

  return (
    <Tabs screenOptions={screenOptions}>
      <Tabs.Screen
        name="dashboard"
        options={{
          title: 'Dashboard',
          tabBarIcon: ({ color, size }) => (
            <LayoutDashboard size={size} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="orders"
        options={{
          title: 'Queue',
          tabBarBadge: badgeCount > 0 ? badgeCount : undefined,
          tabBarBadgeStyle: {
            backgroundColor: palette.accentPrimary,
            color: palette.accentPrimaryText,
            fontSize: 10,
            fontWeight: '700',
          },
          tabBarIcon: ({ color, size }) => (
            <ClipboardCheck size={size} color={color} />
          ),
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
        name="partners"
        options={{
          title: 'Directory',
          tabBarIcon: ({ color, size }) => <Building2 size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Account',
          tabBarIcon: ({ color, size }) => <UserCheck size={size} color={color} />,
        }}
      />
    </Tabs>
  );
}
