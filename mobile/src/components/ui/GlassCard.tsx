import React from 'react';
import { Platform, StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { BlurView } from 'expo-blur';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING } from '../../theme/tokens';

export type GlassCardVariant = 'elevated' | 'glass' | 'tonal' | 'inverse' | 'flat';

interface GlassCardProps {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  elevated?: boolean;
  blurred?: boolean;
  variant?: GlassCardVariant;
  padding?: number;
}

export function GlassCard({
  children,
  style,
  elevated = true,
  blurred = false,
  variant = 'elevated',
  padding = SPACING.lg,
}: GlassCardProps) {
  const { palette, mode } = useTheme();

  const resolvedVariant: GlassCardVariant =
    blurred && variant === 'elevated' ? 'glass' : variant;

  const isGlass = resolvedVariant === 'glass';
  const isInverse = resolvedVariant === 'inverse';

  const bg =
    isGlass
      ? palette.glassBackdrop
      : resolvedVariant === 'tonal'
        ? palette.surfaceLow
        : isInverse
          ? palette.inverseSurface
          : resolvedVariant === 'flat'
            ? palette.surfaceContainer
            : palette.surfaceGlass;

  const borderColor = isGlass
    ? palette.glassBorder
    : isInverse
      ? mode === 'dark'
        ? 'rgba(144, 210, 206, 0.22)'
        : 'rgba(255, 255, 255, 0.14)'
      : palette.borderSubtle;

  const topHighlight = isGlass
    ? palette.surfaceSpecularHighlight
    : isInverse
      ? 'rgba(255, 255, 255, 0.18)'
      : resolvedVariant === 'elevated'
        ? mode === 'dark'
          ? 'rgba(255, 255, 255, 0.10)'
          : 'rgba(255, 255, 255, 0.90)'
        : null;

  const shouldShadow =
    elevated &&
    (resolvedVariant === 'elevated' || isGlass || isInverse);

  const shadowStyle: ViewStyle = !shouldShadow
    ? {}
    : Platform.OS === 'ios'
      ? {
          shadowColor: mode === 'dark' ? '#000000' : '#181C1A',
          shadowOffset: { width: 0, height: isInverse ? 8 : 3 },
          shadowOpacity: isInverse
            ? 0.16
            : mode === 'dark'
              ? 0.24
              : 0.05,
          shadowRadius: isInverse ? 18 : 10,
        }
      : {
          elevation: isInverse ? 4 : mode === 'dark' ? 2 : 1,
        };

  return (
    <View
      style={[
        styles.container,
        {
          backgroundColor: bg,
          borderColor,
          borderWidth: resolvedVariant === 'tonal' || resolvedVariant === 'flat' ? StyleSheet.hairlineWidth : 1,
        },
        shadowStyle,
        style,
      ]}
    >
      {isGlass ? (
        <BlurView
          intensity={mode === 'dark' ? 28 : 44}
          tint={mode === 'dark' ? 'dark' : 'light'}
          style={StyleSheet.absoluteFill}
        />
      ) : null}

      {topHighlight ? (
        <View
          pointerEvents="none"
          style={[styles.specularEdge, { backgroundColor: topHighlight }]}
        />
      ) : null}

      <View style={{ padding }}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderRadius: RADII.lg,
    overflow: 'hidden',
  },
  specularEdge: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
  },
});
