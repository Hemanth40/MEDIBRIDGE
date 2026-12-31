import React, { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { ArrowLeft, KeyRound, Mail } from 'lucide-react-native';
import { authApi } from '../../api/authApi';
import { ApiError } from '../../api/client';
import { FormInput } from '../../components/ui/FormInput';
import { GlassCard } from '../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { SuccessNotice } from '../../components/ui/StateViews';
import { useTheme } from '../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { useSafeBack } from '../../utils/navigation';

export default function ForgotPasswordScreen() {
  const { palette } = useTheme();
  const safeBack = useSafeBack('/(auth)/login');
  const [email, setEmail] = useState('');
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [step, setStep] = useState<'request' | 'reset'>('request');
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const handleRequest = async () => {
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await authApi.forgotPassword(email.trim());
      setNotice(res.message);
      if (res.dev_reset_token) {
        setToken(res.dev_reset_token);
      }
      setStep('reset');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to send reset request.');
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async () => {
    setError(null);
    setNotice(null);
    if (!/[A-Za-z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setError('Password must include at least one letter and one number.');
      return;
    }
    setLoading(true);
    try {
      const res = await authApi.resetPassword({
        token: token.trim(),
        new_password: newPassword,
      });
      setNotice(res.message);
      setLoading(false);
      timerRef.current = setTimeout(() => router.replace('/(auth)/login'), 900);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to reset password.');
      setLoading(false);
    }
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView contentContainerStyle={styles.container}>
        <Pressable onPress={safeBack} style={styles.backBtn} hitSlop={10}>
          <ArrowLeft size={20} color={palette.textPrimary} />
          <Text style={[styles.backText, { color: palette.textSecondary }]}>
            Back
          </Text>
        </Pressable>

        <Text style={[styles.heading, { color: palette.textPrimary }]}>
          Reset Password
        </Text>
        <Text style={[styles.sub, { color: palette.textSecondary }]}>
          All existing mobile sessions are revoked as soon as your password is updated.
        </Text>

        <GlassCard elevated>
          {notice ? <SuccessNotice message={notice} /> : null}
          {error ? (
            <View
              style={[
                styles.errorBox,
                {
                  backgroundColor: palette.statusDangerSoft,
                  borderColor: palette.statusDanger,
                },
              ]}
            >
              <Text style={[styles.errorText, { color: palette.statusDanger }]}>
                {error}
              </Text>
            </View>
          ) : null}

          {step === 'request' ? (
            <>
              <FormInput
                label="Registered Email"
                placeholder="name@example.com"
                autoCapitalize="none"
                keyboardType="email-address"
                leftIcon={<Mail size={18} color={palette.textMuted} />}
                value={email}
                onChangeText={setEmail}
              />
              <PrimaryButton
                title="Request Reset Token"
                size="lg"
                loading={loading}
                disabled={!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())}
                onPress={handleRequest}
              />
            </>
          ) : (
            <>
              <FormInput
                label="Reset Token"
                placeholder="Paste reset token"
                autoCapitalize="none"
                autoCorrect={false}
                leftIcon={<KeyRound size={18} color={palette.textMuted} />}
                value={token}
                onChangeText={setToken}
              />
              <FormInput
                label="New Password"
                placeholder="Min 8 chars with letters & digits"
                isPassword
                value={newPassword}
                onChangeText={setNewPassword}
              />
              <PrimaryButton
                title="Update Password"
                size="lg"
                loading={loading}
                disabled={token.trim().length < 16 || newPassword.length < 8}
                onPress={handleReset}
              />
              <Pressable
                onPress={() => {
                  setStep('request');
                  setToken('');
                  setNewPassword('');
                  setError(null);
                  setNotice(null);
                }}
                style={{ marginTop: SPACING.md, alignItems: 'center' }}
              >
                <Text style={{ ...TYPOGRAPHY.caption, color: palette.accentText, fontWeight: '700' }}>
                  Use another email or resend token
                </Text>
              </Pressable>
            </>
          )}
        </GlassCard>
      </KeyboardScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxl,
  },
  backBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingVertical: SPACING.md,
    alignSelf: 'flex-start',
  },
  backText: {
    ...TYPOGRAPHY.bodyMedium,
  },
  heading: {
    ...TYPOGRAPHY.h1,
    marginBottom: 6,
  },
  sub: {
    ...TYPOGRAPHY.body,
    marginBottom: SPACING.xl,
  },
  errorBox: {
    borderWidth: 1,
    borderRadius: 12,
    padding: SPACING.md,
    marginBottom: SPACING.md,
  },
  errorText: {
    ...TYPOGRAPHY.caption,
  },
});
