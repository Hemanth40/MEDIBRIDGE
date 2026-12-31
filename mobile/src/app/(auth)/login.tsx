import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { router } from 'expo-router';
import { ArrowLeft, ArrowRight, Lock, Mail } from 'lucide-react-native';
import { authApi } from '../../api/authApi';
import { ApiError } from '../../api/client';
import { BrandLogo } from '../../components/ui/BrandLogo';
import { FormInput } from '../../components/ui/FormInput';
import { GlassCard } from '../../components/ui/GlassCard';
import { IconButton, PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { LoginFormValues, loginSchema } from '../../features/auth/schemas';
import { getHomeRouteForRole, useAuthStore } from '../../store/authStore';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { useSafeBack } from '../../utils/navigation';

export default function LoginScreen() {
  const { palette } = useTheme();
  const setSession = useAuthStore((s) => s.setSession);
  const safeBack = useSafeBack('/(auth)/onboarding');
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { identifier: '', password: '' },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const response = await authApi.login({
        identifier: values.identifier.trim(),
        password: values.password,
        device_info: `${Platform.OS}-medibridge`,
      });
      await setSession(response);
      router.replace(getHomeRouteForRole(response.user.active_role) as never);
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError('Unable to reach MediBridge server. Check your connection.');
      }
    }
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={styles.container}
          keyboardShouldPersistTaps="handled"
        >
          <IconButton
            accessibilityLabel="Back"
            variant="glass"
            size="md"
            onPress={safeBack}
            icon={<ArrowLeft size={18} color={palette.textPrimary} />}
            style={{ marginBottom: SPACING.md }}
          />

          <View style={styles.header}>
            <BrandLogo size={46} subtitle="Clinical & Pharmacy Care" />
            <Text style={[styles.heading, { color: palette.textPrimary }]}>
              Trusted pharmacy care, at your doorstep
            </Text>
            <Text style={[styles.subheading, { color: palette.textSecondary }]}>
              Sign in to order medicines, review prescriptions, or manage dispatches.
            </Text>
          </View>

          <GlassCard padding={SPACING.xl}>
            {serverError ? (
              <View
                style={[
                  styles.errorBox,
                  { backgroundColor: palette.statusDangerSoft },
                ]}
              >
                <Text style={[styles.errorText, { color: palette.statusDanger }]}>
                  {serverError}
                </Text>
              </View>
            ) : null}

            <Controller
              control={control}
              name="identifier"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Email or Phone Number"
                  placeholder="name@medibridge.in or +9198450..."
                  autoCapitalize="none"
                  keyboardType="default"
                  leftIcon={<Mail size={18} color={palette.textMuted} />}
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.identifier?.message}
                />
              )}
            />

            <Controller
              control={control}
              name="password"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Password"
                  placeholder="Enter your password"
                  isPassword
                  leftIcon={<Lock size={18} color={palette.textMuted} />}
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.password?.message}
                />
              )}
            />

            <Pressable
              onPress={() => router.push('/(auth)/forgot-password')}
              style={styles.forgotLink}
            >
              <Text style={[styles.forgotText, { color: palette.accentPrimary }]}>
                Forgot password?
              </Text>
            </Pressable>

            <PrimaryButton
              title="Sign In"
              size="lg"
              loading={isSubmitting}
              onPress={handleSubmit(onSubmit)}
              rightIcon={<ArrowRight size={18} color={palette.accentPrimaryText} />}
            />
          </GlassCard>

          <Pressable
            onPress={() => router.push('/(auth)/register')}
            style={styles.footerLink}
          >
            <Text style={[styles.footerText, { color: palette.textSecondary }]}>
              New to MediBridge?{' '}
              <Text style={{ color: palette.accentPrimary, fontWeight: '700' }}>
                Create Account
              </Text>
            </Text>
          </Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxl,
    justifyContent: 'center',
  },
  backBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    alignSelf: 'flex-start',
    marginBottom: SPACING.md,
  },
  backText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  header: {
    marginBottom: SPACING.xl,
  },
  heading: {
    ...TYPOGRAPHY.display,
    fontSize: 26,
    lineHeight: 32,
    marginTop: SPACING.lg,
    marginBottom: 6,
  },
  subheading: {
    ...TYPOGRAPHY.body,
  },
  errorBox: {
    borderRadius: RADII.md,
    padding: SPACING.md,
    marginBottom: SPACING.md,
  },
  errorText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  forgotLink: {
    alignSelf: 'flex-end',
    marginBottom: SPACING.lg,
  },
  forgotText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  footerLink: {
    alignItems: 'center',
    marginTop: SPACING.xl,
    paddingVertical: SPACING.sm,
  },
  footerText: {
    ...TYPOGRAPHY.body,
  },
});
