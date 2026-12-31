import React from 'react';
import { Stack } from 'expo-router';
import { RoleAuthGuard } from '../../components/navigation/RoleShell';

export default function DeliveryStackLayout() {
  return (
    <RoleAuthGuard requiredRole="DELIVERY_PARTNER">
      <Stack screenOptions={{ headerShown: false, animation: 'slide_from_right' }}>
        <Stack.Screen name="(tabs)" />
      </Stack>
    </RoleAuthGuard>
  );
}
