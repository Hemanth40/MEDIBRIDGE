import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from 'react-native-svg';
import { useTheme } from '../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../theme/tokens';

export function BrandLogo({
  size = 44,
  showWordmark = true,
  subtitle,
}: {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string;
}) {
  const { palette } = useTheme();

  return (
    <View style={styles.row}>
      <Svg width={size} height={size} viewBox="0 0 48 48">
        <Defs>
          <LinearGradient id="mbGrad" x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0%" stopColor="#0F5C59" />
            <Stop offset="100%" stopColor="#004341" />
          </LinearGradient>
        </Defs>
        <Rect x="2" y="2" width="44" height="44" rx="14" fill="url(#mbGrad)" />
        <Path
          d="M21 12h6a1 1 0 0 1 1 1v7h7a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-7v7a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1v-7h-7a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1h7v-7a1 1 0 0 1 1-1z"
          fill="#FFFFFF"
        />
        <Rect x="31" y="10" width="6" height="6" rx="3" fill="#FFDBCF" />
      </Svg>
      {showWordmark ? (
        <View style={{ minWidth: 0 }}>
          <Text style={[styles.wordmark, { color: palette.textPrimary }]}>
            MediBridge
          </Text>
          {subtitle ? (
            <Text style={[styles.subtitle, { color: palette.textSecondary }]}>
              {subtitle}
            </Text>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
  },
  wordmark: {
    ...TYPOGRAPHY.h1,
    letterSpacing: -0.4,
  },
  subtitle: {
    ...TYPOGRAPHY.caption,
  },
});
