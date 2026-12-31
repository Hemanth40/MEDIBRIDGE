import React from 'react';
import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { BlurView } from 'expo-blur';
import { Redirect } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { BrandLogo } from '../ui/BrandLogo';
import { ScreenBackground } from '../ui/ScreenBackground';
import { getHomeRouteForRole, useAuthStore } from '../../store/authStore';
import { useTheme } from '../../theme/ThemeContext';
import { RoleCode } from '../../types/auth';

export function RoleAuthGuard({
  requiredRole,
  children,
}: {
  requiredRole: RoleCode;
  children: React.ReactNode;
}) {
  const { palette } = useTheme();
  const { hydrated, accessToken, user } = useAuthStore();

  if (!hydrated) {
    return (
      <ScreenBackground>
        <View style={styles.center}>
          <BrandLogo size={48} showWordmark subtitle="Restoring secure workspace" />
          <ActivityIndicator
            size="small"
            color={palette.accentPrimary}
            style={{ marginTop: 18 }}
          />
        </View>
      </ScreenBackground>
    );
  }

  if (!accessToken || !user) {
    return <Redirect href="/(auth)/login" />;
  }

  if (user.active_role !== requiredRole) {
    return <Redirect href={getHomeRouteForRole(user.active_role) as never} />;
  }

  return <>{children}</>;
}

export function useRoleTabBarScreenOptions() {
  const { palette, mode } = useTheme();
  const insets = useSafeAreaInsets();

  return {
    headerShown: false,
    tabBarActiveTintColor: palette.accentPrimary,
    tabBarInactiveTintColor: palette.textMuted,
    tabBarStyle: {
      backgroundColor: palette.tabBarBg,
      borderTopColor: palette.glassBorder,
      borderTopWidth: StyleSheet.hairlineWidth,
      height: 62 + insets.bottom,
      paddingBottom: Math.max(insets.bottom, 8),
      paddingTop: 7,
      paddingHorizontal: 6,
      shadowColor: mode === 'dark' ? '#000000' : '#181C1A',
      shadowOffset: { width: 0, height: -4 },
      shadowOpacity: mode === 'dark' ? 0.28 : 0.06,
      shadowRadius: 14,
      elevation: 10,
    },
    tabBarItemStyle: {
      borderRadius: 12,
      marginHorizontal: 2,
    },
    tabBarBackground: () => (
      <BlurView
        intensity={mode === 'dark' ? 36 : 54}
        tint={mode === 'dark' ? 'dark' : 'light'}
        style={[
          StyleSheet.absoluteFill,
          { backgroundColor: palette.tabBarBg },
        ]}
      />
    ),
    tabBarLabelStyle: {
      fontSize: 11,
      fontWeight: '600' as const,
      letterSpacing: 0.1,
      marginTop: 1,
    },
  };
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
