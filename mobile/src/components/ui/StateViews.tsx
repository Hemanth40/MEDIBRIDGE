import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { AlertTriangle, CheckCircle2, Inbox } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { GlassCard } from './GlassCard';
import { PrimaryButton } from './PrimaryButton';

export function EmptyStateView({
  title,
  description,
  actionLabel,
  onAction,
  icon,
}: {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
  icon?: React.ReactNode;
}) {
  const { palette } = useTheme();

  return (
    <GlassCard style={styles.card}>
      <View style={styles.center}>
        <View style={[styles.iconBadge, { backgroundColor: palette.accentSoft }]}>
          {icon ?? <Inbox size={24} color={palette.accentPrimary} />}
        </View>
        <Text style={[styles.title, { color: palette.textPrimary }]}>{title}</Text>
        <Text style={[styles.desc, { color: palette.textSecondary }]}>{description}</Text>
        {actionLabel && onAction ? (
          <PrimaryButton title={actionLabel} onPress={onAction} style={styles.btn} />
        ) : null}
      </View>
    </GlassCard>
  );
}

export function ErrorStateView({
  title = 'Unable to load right now',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  const { palette } = useTheme();

  return (
    <GlassCard style={styles.card}>
      <View style={styles.center}>
        <View style={[styles.iconBadge, { backgroundColor: palette.statusDangerSoft }]}>
          <AlertTriangle size={24} color={palette.statusDanger} />
        </View>
        <Text style={[styles.title, { color: palette.textPrimary }]}>{title}</Text>
        <Text style={[styles.desc, { color: palette.textSecondary }]}>{message}</Text>
        {onRetry ? (
          <PrimaryButton
            title="Try Again"
            variant="secondary"
            onPress={onRetry}
            style={styles.btn}
          />
        ) : null}
      </View>
    </GlassCard>
  );
}

export function SuccessNotice({ message }: { message: string }) {
  const { palette } = useTheme();
  return (
    <View
      style={[
        styles.notice,
        {
          backgroundColor: palette.statusSuccessSoft,
          borderColor: palette.statusSuccess,
        },
      ]}
    >
      <CheckCircle2 size={18} color={palette.statusSuccess} />
      <Text style={[styles.noticeText, { color: palette.statusSuccess }]}>{message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    marginVertical: SPACING.md,
  },
  center: {
    alignItems: 'center',
    paddingVertical: SPACING.md,
  },
  iconBadge: {
    width: 52,
    height: 52,
    borderRadius: 26,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.md,
  },
  title: {
    ...TYPOGRAPHY.h2,
    textAlign: 'center',
    marginBottom: 6,
  },
  desc: {
    ...TYPOGRAPHY.body,
    textAlign: 'center',
    marginBottom: SPACING.md,
  },
  btn: {
    marginTop: SPACING.xs,
    minWidth: 160,
  },
  notice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    padding: SPACING.md,
    borderRadius: 12,
    borderWidth: 1,
    marginBottom: SPACING.md,
  },
  noticeText: {
    ...TYPOGRAPHY.bodyMedium,
    flex: 1,
  },
});
