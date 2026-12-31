import React from 'react';
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { router } from 'expo-router';
import {
  ArrowRight,
  MapPin,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
} from 'lucide-react-native';
import { BrandLogo } from '../../components/ui/BrandLogo';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ActionSheetList } from '../../components/ui/SettingsListCard';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

export default function OnboardingScreen() {
  const { palette, toggleTheme, mode } = useTheme();

  return (
    <ScreenBackground withBottomInset>
      <ScrollView
        contentContainerStyle={styles.container}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.topRow}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Switch color theme"
            onPress={toggleTheme}
            style={[styles.iconPill, { backgroundColor: palette.surfaceLow }]}
          >
            {mode === 'dark' ? (
              <Sun size={15} color={palette.accentPrimary} />
            ) : (
              <Moon size={15} color={palette.textSecondary} />
            )}
            <Text style={[styles.pillText, { color: palette.textSecondary }]}>
              {mode === 'dark' ? 'Dark' : 'Light'}
            </Text>
          </Pressable>

          <PrimaryButton
            title="Sign In"
            variant="glass"
            size="sm"
            onPress={() => router.replace('/(auth)/login')}
          />
        </View>

        <View style={styles.heroCenter}>
          <BrandLogo size={60} showWordmark={false} />
          <Text style={[styles.title, { color: palette.textPrimary }]}>
            MediBridge
          </Text>
          <Text style={[styles.tagline, { color: palette.textSecondary }]}>
            Coordinated Pharmacy Care, Verified Prescriptions & Direct Delivery
          </Text>
        </View>

        <ActionSheetList
          items={[
            {
              key: 'ai',
              icon: <Sparkles size={19} color={palette.accentPrimary} />,
              iconBg: palette.accentSoft,
              title: 'AI-Assisted Rx Verification',
              subtitle: 'Structured extraction reviewed by a licensed pharmacist',
            },
            {
              key: 'hub',
              icon: <ShieldCheck size={19} color={palette.secondary} />,
              iconBg: palette.secondarySoft,
              title: 'Hub & Partner Fulfilment',
              subtitle: 'Orders sourced cleanly from Central Hub & nearby pharmacies',
            },
            {
              key: 'track',
              icon: <MapPin size={19} color={palette.tertiary} />,
              iconBg: palette.tertiarySoft,
              title: 'Live Open-Source Tracking',
              subtitle: 'Doorstep or meet-at-location secured with 6-digit OTP',
            },
          ]}
        />

        <View style={styles.footerCta}>
          <PrimaryButton
            title="Get Started"
            size="lg"
            onPress={() => router.push('/(auth)/register')}
            rightIcon={<ArrowRight size={18} color={palette.accentPrimaryText} />}
          />
          <Pressable
            accessibilityRole="button"
            onPress={() => router.push('/(auth)/login')}
            style={styles.secondaryLink}
          >
            <Text style={[styles.secondaryText, { color: palette.textSecondary }]}>
              Already registered?{' '}
              <Text style={{ color: palette.accentPrimary, fontWeight: '700' }}>
                Sign In
              </Text>
            </Text>
          </Pressable>
        </View>
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xl,
    justifyContent: 'space-between',
  },
  topRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: SPACING.md,
  },
  iconPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADII.pill,
  },
  pillText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  signInChip: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: 8,
    borderRadius: RADII.pill,
  },
  skipText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  heroCenter: {
    alignItems: 'center',
    marginTop: SPACING.md,
    marginBottom: SPACING.xl,
    gap: SPACING.sm,
  },
  title: {
    ...TYPOGRAPHY.display,
    fontSize: 32,
    lineHeight: 38,
    marginTop: SPACING.xs,
  },
  tagline: {
    ...TYPOGRAPHY.body,
    textAlign: 'center',
    paddingHorizontal: SPACING.md,
  },
  footerCta: {
    marginTop: SPACING.md,
  },
  secondaryLink: {
    alignItems: 'center',
    marginTop: SPACING.md,
    paddingVertical: 8,
  },
  secondaryText: {
    ...TYPOGRAPHY.body,
  },
});
