import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import { ClipboardList, Home, ShoppingBag, User } from 'lucide-react-native';
import { ordersApi } from '../../../api/ordersApi';
import { useRoleTabBarScreenOptions } from '../../../components/navigation/RoleShell';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';

export default function CustomerTabsLayout() {
  const { palette } = useTheme();
  const { user, accessToken } = useAuthStore();
  const screenOptions = useRoleTabBarScreenOptions();

  const cartQuery = useQuery({
    queryKey: ['customer', 'cart'],
    queryFn: ordersApi.getCart,
    enabled: Boolean(accessToken && user?.active_role === 'CUSTOMER'),
  });

  const cartCount = cartQuery.data?.item_count ?? 0;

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
        name="orders"
        options={{
          title: 'Orders',
          tabBarIcon: ({ color, size }) => <ClipboardList size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="cart"
        options={{
          title: 'Cart',
          tabBarBadge: cartCount > 0 ? cartCount : undefined,
          tabBarBadgeStyle: {
            backgroundColor: palette.accentPrimary,
            color: palette.accentPrimaryText,
            fontSize: 10,
            fontWeight: '700',
          },
          tabBarIcon: ({ color, size }) => <ShoppingBag size={size} color={color} />,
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
