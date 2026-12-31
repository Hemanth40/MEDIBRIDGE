import React from 'react';
import { Stack } from 'expo-router';
import { RoleAuthGuard } from '../../components/navigation/RoleShell';

export default function CustomerStackLayout() {
  return (
    <RoleAuthGuard requiredRole="CUSTOMER">
      <Stack screenOptions={{ headerShown: false, animation: 'slide_from_right' }}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="catalog" />
        <Stack.Screen name="medicine/[id]" />
        <Stack.Screen name="checkout" />
        <Stack.Screen name="addresses" />
        <Stack.Screen name="order/[id]" />
        <Stack.Screen name="prescriptions" />
        <Stack.Screen name="prescription-upload" />
      </Stack>
    </RoleAuthGuard>
  );
}
