import React from 'react';
import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { Redirect } from 'expo-router';
import { ScreenBackground } from '../components/ui/ScreenBackground';
import { BrandLogo } from '../components/ui/BrandLogo';
import { getHomeRouteForRole, useAuthStore } from '../store/authStore';
import { useTheme } from '../theme/ThemeContext';

export default function IndexGate() {
  const { hydrated, accessToken, user } = useAuthStore();
  const { palette } = useTheme();

  if (!hydrated) {
    return (
      <ScreenBackground>
        <View style={styles.center}>
          <BrandLogo size={54} showWordmark subtitle="Coordinated Medicine Care" />
          <ActivityIndicator
            size="small"
            color={palette.accentPrimary}
            style={styles.spinner}
          />
        </View>
      </ScreenBackground>
    );
  }

  if (accessToken && user) {
    return <Redirect href={getHomeRouteForRole(user.active_role) as never} />;
  }

  return <Redirect href="/(auth)/onboarding" />;
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  spinner: {
    marginTop: 20,
  },
});
