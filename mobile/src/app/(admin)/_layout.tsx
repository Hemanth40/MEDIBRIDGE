import React from 'react';
import { Stack } from 'expo-router';
import { RoleAuthGuard } from '../../components/navigation/RoleShell';

export default function AdminStackLayout() {
  return (
    <RoleAuthGuard requiredRole="ADMIN_PHARMACIST">
      <Stack screenOptions={{ headerShown: false, animation: 'slide_from_right' }}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="orders/[id]" />
        <Stack.Screen name="prescriptions/[id]" />
        <Stack.Screen name="reports" />
      </Stack>
    </RoleAuthGuard>
  );
}
