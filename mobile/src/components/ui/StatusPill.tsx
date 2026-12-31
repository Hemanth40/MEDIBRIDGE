import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, TYPOGRAPHY } from '../../theme/tokens';

export type StatusTone = 'success' | 'warning' | 'danger' | 'info' | 'neutral';

export function StatusPill({
  label,
  tone = 'neutral',
  dot = false,
}: {
  label: string;
  tone?: StatusTone;
  dot?: boolean;
}) {
  const { palette, mode } = useTheme();

  const colors = {
    success: {
      bg: palette.statusSuccessSoft,
      text: palette.statusSuccess,
      border: mode === 'dark' ? 'rgba(114, 218, 166, 0.24)' : 'rgba(0, 108, 71, 0.16)',
    },
    warning: {
      bg: palette.statusWarningSoft,
      text: palette.statusWarning,
      border: mode === 'dark' ? 'rgba(255, 182, 142, 0.26)' : 'rgba(155, 69, 0, 0.18)',
    },
    danger: {
      bg: palette.statusDangerSoft,
      text: palette.statusDanger,
      border: mode === 'dark' ? 'rgba(255, 180, 171, 0.26)' : 'rgba(186, 26, 26, 0.18)',
    },
    info: {
      bg: palette.statusInfoSoft,
      text: palette.statusInfo,
      border: mode === 'dark' ? 'rgba(143, 206, 250, 0.26)' : 'rgba(0, 64, 93, 0.18)',
    },
    neutral: {
      bg: palette.surfaceLow,
      text: palette.textSecondary,
      border: palette.borderSubtle,
    },
  }[tone];

  return (
    <View
      style={[
        styles.pill,
        { backgroundColor: colors.bg, borderColor: colors.border },
      ]}
    >
      {dot ? <View style={[styles.dot, { backgroundColor: colors.text }]} /> : null}
      <Text style={[TYPOGRAPHY.micro, styles.text, { color: colors.text }]} numberOfLines={1}>
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADII.pill,
    borderWidth: StyleSheet.hairlineWidth === 0 ? 1 : 1,
    gap: 5,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  text: {
    fontSize: 10.5,
    lineHeight: 13,
    letterSpacing: 0.45,
    textTransform: 'uppercase',
    fontVariant: ['tabular-nums'],
  },
});
