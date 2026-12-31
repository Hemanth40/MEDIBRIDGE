import React, { useState } from 'react';
import {
  ActivityIndicator,
  Animated,
  Platform,
  Pressable,
  StyleProp,
  StyleSheet,
  Text,
  TextStyle,
  View,
  ViewStyle,
} from 'react-native';
import { BlurView } from 'expo-blur';
import { LinearGradient } from 'expo-linear-gradient';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING } from '../../theme/tokens';

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'tertiary'
  | 'glass'
  | 'accent'
  | 'destructive'
  | 'danger'
  | 'ghost';

export type ButtonSize = 'sm' | 'md' | 'lg';

interface PrimaryButtonProps {
  title: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  disabled?: boolean;
  rightIcon?: React.ReactNode;
  leftIcon?: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
  accessibilityLabel?: string;
}

const SIZE_SPECS: Record<
  ButtonSize,
  { minHeight: number; paddingHorizontal: number; borderRadius: number; fontSize: number; lineHeight: number }
> = {
  sm: {
    minHeight: 36,
    paddingHorizontal: 14,
    borderRadius: 10,
    fontSize: 13,
    lineHeight: 18,
  },
  md: {
    minHeight: 42,
    paddingHorizontal: 16,
    borderRadius: RADII.control,
    fontSize: 14,
    lineHeight: 20,
  },
  lg: {
    minHeight: 46,
    paddingHorizontal: 20,
    borderRadius: RADII.buttonLg,
    fontSize: 15,
    lineHeight: 20,
  },
};

function extractLayoutStyle(style?: StyleProp<ViewStyle>): ViewStyle | undefined {
  const flat = StyleSheet.flatten(style);
  if (!flat) return undefined;
  const layout: ViewStyle = {};
  const layoutKeys: (keyof ViewStyle)[] = [
    'flex',
    'flexGrow',
    'flexShrink',
    'flexBasis',
    'width',
    'minWidth',
    'maxWidth',
    'alignSelf',
    'margin',
    'marginTop',
    'marginBottom',
    'marginLeft',
    'marginRight',
    'marginHorizontal',
    'marginVertical',
  ];
  for (const key of layoutKeys) {
    if (flat[key] !== undefined) {
      (layout as Record<string, unknown>)[key] = flat[key];
    }
  }
  return layout;
}

export function PrimaryButton({
  title,
  onPress,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  rightIcon,
  leftIcon,
  style,
  textStyle,
  accessibilityLabel,
}: PrimaryButtonProps) {
  const { palette, mode } = useTheme();
  const [scale] = useState(() => new Animated.Value(1));
  const isDisabled = disabled || loading;
  const normalizedVariant =
    variant === 'danger'
      ? 'destructive'
      : variant === 'tertiary'
        ? 'glass'
        : variant;
  const spec = SIZE_SPECS[size];
  const layoutStyle = extractLayoutStyle(style);

  const animateScale = (toValue: number) => {
    Animated.spring(scale, {
      toValue,
      useNativeDriver: true,
      speed: 38,
      bounciness: 0,
    }).start();
  };

  const textColor =
    normalizedVariant === 'primary' || normalizedVariant === 'accent'
      ? palette.accentPrimaryText
      : normalizedVariant === 'destructive'
        ? palette.statusDanger
        : normalizedVariant === 'ghost'
          ? palette.accentText
          : palette.textPrimary;

  const isGradient =
    normalizedVariant === 'primary' || normalizedVariant === 'accent';
  const isBlurGlass = normalizedVariant === 'glass';

  const gradientColors: [string, string] =
    normalizedVariant === 'accent'
      ? [palette.secondaryGradientStart, palette.secondaryGradientEnd]
      : [palette.primaryGradientStart, palette.primaryGradientEnd];

  const surfaceBg =
    normalizedVariant === 'secondary'
      ? palette.surfaceGlass
      : normalizedVariant === 'glass'
        ? palette.glassBackdrop
        : normalizedVariant === 'destructive'
          ? palette.dangerGlassBg
          : 'transparent';

  const borderColor =
    isGradient
      ? mode === 'dark'
        ? 'rgba(255, 255, 255, 0.20)'
        : 'rgba(0, 0, 0, 0.12)'
      : normalizedVariant === 'destructive'
        ? palette.dangerGlassBorder
        : normalizedVariant === 'glass'
          ? palette.glassBorder
          : normalizedVariant === 'secondary'
            ? palette.borderSubtle
            : 'transparent';

  const topHighlightColor = isGradient
    ? palette.buttonSpecularHighlight
    : normalizedVariant === 'destructive'
      ? mode === 'dark'
        ? 'rgba(255, 255, 255, 0.10)'
        : 'rgba(255, 255, 255, 0.55)'
      : normalizedVariant === 'secondary' || normalizedVariant === 'glass'
        ? palette.surfaceSpecularHighlight
        : 'transparent';

  const hasElevation =
    !isDisabled &&
    (isGradient ||
      normalizedVariant === 'secondary' ||
      normalizedVariant === 'glass');

  const shadowStyle: ViewStyle = !hasElevation
    ? {}
    : Platform.OS === 'ios'
      ? {
          shadowColor:
            normalizedVariant === 'accent'
              ? '#A23E18'
              : normalizedVariant === 'primary'
                ? '#004341'
                : '#181C1A',
          shadowOffset: { width: 0, height: isGradient ? 3 : 2 },
          shadowOpacity: isGradient ? (mode === 'dark' ? 0.25 : 0.18) : 0.06,
          shadowRadius: isGradient ? 8 : 5,
        }
      : {
          elevation: isGradient ? 2 : 1,
        };

  return (
    <Animated.View style={[layoutStyle, { transform: [{ scale }] }]}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel ?? title}
        accessibilityState={{ disabled: isDisabled, busy: loading }}
        onPress={onPress}
        onPressIn={() => !isDisabled && animateScale(0.975)}
        onPressOut={() => animateScale(1)}
        disabled={isDisabled}
        style={({ pressed }) => [
          styles.surface,
          {
            minHeight: spec.minHeight,
            paddingHorizontal: spec.paddingHorizontal,
            borderRadius: spec.borderRadius,
            backgroundColor: surfaceBg,
            borderColor,
            borderWidth: normalizedVariant === 'ghost' ? 0 : StyleSheet.hairlineWidth === 0 ? 1 : 1,
            opacity: isDisabled ? 0.48 : 1,
          },
          shadowStyle,
          pressed && normalizedVariant === 'ghost'
            ? { backgroundColor: palette.accentSoft }
            : null,
        ]}
      >
        {({ pressed }) => (
          <>
            {isGradient ? (
              <LinearGradient
                colors={gradientColors}
                start={{ x: 0.5, y: 0 }}
                end={{ x: 0.5, y: 1 }}
                style={StyleSheet.absoluteFill}
              />
            ) : isBlurGlass ? (
              <BlurView
                intensity={mode === 'dark' ? 28 : 42}
                tint={mode === 'dark' ? 'dark' : 'light'}
                style={StyleSheet.absoluteFill}
              />
            ) : null}

            {topHighlightColor !== 'transparent' ? (
              <View
                pointerEvents="none"
                style={[styles.specularEdge, { backgroundColor: topHighlightColor }]}
              />
            ) : null}

            {pressed && !isDisabled ? (
              <View
                pointerEvents="none"
                style={[
                  StyleSheet.absoluteFill,
                  {
                    backgroundColor:
                      mode === 'dark'
                        ? 'rgba(255, 255, 255, 0.08)'
                        : 'rgba(24, 28, 26, 0.06)',
                  },
                ]}
              />
            ) : null}

            <View style={styles.inner}>
              {loading ? (
                <ActivityIndicator size="small" color={textColor} />
              ) : (
                <>
                  {leftIcon ? <View style={styles.iconSlot}>{leftIcon}</View> : null}
                  <Text
                    numberOfLines={1}
                    style={[
                      styles.label,
                      {
                        color: textColor,
                        fontSize: spec.fontSize,
                        lineHeight: spec.lineHeight,
                      },
                      textStyle,
                    ]}
                  >
                    {title}
                  </Text>
                  {rightIcon ? <View style={styles.iconSlot}>{rightIcon}</View> : null}
                </>
              )}
            </View>
          </>
        )}
      </Pressable>
    </Animated.View>
  );
}

export type IconButtonVariant =
  | 'primary'
  | 'glass'
  | 'tonal'
  | 'destructive'
  | 'ghost';

interface IconButtonProps {
  icon: React.ReactNode;
  onPress: () => void;
  accessibilityLabel: string;
  variant?: IconButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  badge?: number | string;
  style?: StyleProp<ViewStyle>;
}

const ICON_SIZE_SPECS: Record<ButtonSize, { box: number; radius: number }> = {
  sm: { box: 32, radius: 10 },
  md: { box: 36, radius: RADII.control },
  lg: { box: 42, radius: RADII.buttonLg },
};

export function IconButton({
  icon,
  onPress,
  accessibilityLabel,
  variant = 'glass',
  size = 'md',
  disabled = false,
  loading = false,
  badge,
  style,
}: IconButtonProps) {
  const { palette, mode } = useTheme();
  const [scale] = useState(() => new Animated.Value(1));
  const isDisabled = disabled || loading;
  const spec = ICON_SIZE_SPECS[size];
  const layoutStyle = extractLayoutStyle(style);

  const animateScale = (toValue: number) => {
    Animated.spring(scale, {
      toValue,
      useNativeDriver: true,
      speed: 42,
      bounciness: 0,
    }).start();
  };

  const isPrimary = variant === 'primary';
  const isGlass = variant === 'glass';

  const bgColor =
    variant === 'tonal'
      ? palette.accentSoft
      : variant === 'destructive'
        ? palette.dangerGlassBg
        : variant === 'glass'
          ? palette.glassBackdrop
          : 'transparent';

  const borderColor = isPrimary
    ? mode === 'dark'
      ? 'rgba(255, 255, 255, 0.18)'
      : 'rgba(0, 0, 0, 0.12)'
    : variant === 'destructive'
      ? palette.dangerGlassBorder
      : variant === 'glass'
        ? palette.glassBorder
        : variant === 'tonal'
          ? palette.borderStrong
          : 'transparent';

  const spinnerColor = isPrimary
    ? palette.accentPrimaryText
    : variant === 'destructive'
      ? palette.statusDanger
      : palette.accentPrimary;

  return (
    <Animated.View style={[layoutStyle, { transform: [{ scale }] }]}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel}
        accessibilityState={{ disabled: isDisabled, busy: loading }}
        onPress={onPress}
        onPressIn={() => !isDisabled && animateScale(0.94)}
        onPressOut={() => animateScale(1)}
        disabled={isDisabled}
        style={[
          styles.iconBtn,
          {
            width: spec.box,
            height: spec.box,
            borderRadius: spec.radius,
            backgroundColor: bgColor,
            borderColor,
            borderWidth: variant === 'ghost' ? 0 : 1,
            opacity: isDisabled ? 0.48 : 1,
          },
          !isDisabled && (isPrimary || isGlass)
            ? Platform.OS === 'ios'
              ? {
                  shadowColor: isPrimary ? '#004341' : '#181C1A',
                  shadowOffset: { width: 0, height: 2 },
                  shadowOpacity: isPrimary ? 0.18 : 0.06,
                  shadowRadius: 6,
                }
              : { elevation: isPrimary ? 2 : 1 }
            : null,
        ]}
      >
        {({ pressed }) => (
          <>
            {isPrimary ? (
              <LinearGradient
                colors={[palette.primaryGradientStart, palette.primaryGradientEnd]}
                start={{ x: 0.5, y: 0 }}
                end={{ x: 0.5, y: 1 }}
                style={StyleSheet.absoluteFill}
              />
            ) : isGlass ? (
              <BlurView
                intensity={mode === 'dark' ? 28 : 42}
                tint={mode === 'dark' ? 'dark' : 'light'}
                style={StyleSheet.absoluteFill}
              />
            ) : null}

            {(isPrimary || isGlass) ? (
              <View
                pointerEvents="none"
                style={[
                  styles.specularEdge,
                  {
                    backgroundColor: isPrimary
                      ? palette.buttonSpecularHighlight
                      : palette.surfaceSpecularHighlight,
                  },
                ]}
              />
            ) : null}

            {pressed && !isDisabled ? (
              <View
                pointerEvents="none"
                style={[
                  StyleSheet.absoluteFill,
                  {
                    backgroundColor:
                      mode === 'dark'
                        ? 'rgba(255, 255, 255, 0.08)'
                        : 'rgba(24, 28, 26, 0.06)',
                  },
                ]}
              />
            ) : null}

            {loading ? <ActivityIndicator size="small" color={spinnerColor} /> : icon}
          </>
        )}
      </Pressable>

      {badge !== undefined && badge !== '' && Number(badge) !== 0 ? (
        <View style={[styles.badge, { backgroundColor: palette.statusDanger }]}>
          <Text style={styles.badgeText}>{badge}</Text>
        </View>
      ) : null}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  surface: {
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressedOverlay: {},
  specularEdge: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
  },
  inner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SPACING.xs + 2,
  },
  iconSlot: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  label: {
    fontWeight: '600',
    letterSpacing: 0.1,
  },
  iconBtn: {
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  badge: {
    position: 'absolute',
    top: -4,
    right: -4,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  badgeText: {
    color: '#FFFFFF',
    fontSize: 10,
    fontWeight: '700',
  },
});
