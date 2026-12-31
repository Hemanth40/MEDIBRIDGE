import React from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING } from '../../theme/tokens';

export interface SegmentOption<T extends string> {
  key: T;
  label: string;
  badge?: number | string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
}: {
  options: readonly SegmentOption<T>[];
  value: T;
  onChange: (next: T) => void;
}) {
  const { palette, mode } = useTheme();

  return (
    <View
      accessibilityRole="tablist"
      style={[
        styles.track,
        {
          backgroundColor: palette.surfaceLow,
          borderColor: palette.borderSubtle,
        },
      ]}
    >
      {options.map((opt) => {
        const active = opt.key === value;
        const showBadge =
          opt.badge !== undefined && opt.badge !== '' && Number(opt.badge) >= 0;

        return (
          <Pressable
            key={opt.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(opt.key)}
            style={({ pressed }) => [
              styles.tab,
              active
                ? [
                    styles.activeTab,
                    {
                      backgroundColor: palette.surfaceGlass,
                      borderColor: palette.borderSubtle,
                    },
                    Platform.OS === 'ios'
                      ? {
                          shadowColor: mode === 'dark' ? '#000000' : '#181C1A',
                          shadowOffset: { width: 0, height: 1 },
                          shadowOpacity: mode === 'dark' ? 0.2 : 0.07,
                          shadowRadius: 3,
                        }
                      : { elevation: 1 },
                  ]
                : pressed
                  ? { opacity: 0.72 }
                  : null,
            ]}
          >
            {active ? (
              <View
                pointerEvents="none"
                style={[
                  styles.specularEdge,
                  { backgroundColor: palette.surfaceSpecularHighlight },
                ]}
              />
            ) : null}

            <Text
              numberOfLines={1}
              adjustsFontSizeToFit
              minimumFontScale={0.85}
              style={[
                styles.label,
                {
                  color: active ? palette.accentText : palette.textSecondary,
                  fontWeight: active ? '700' : '600',
                },
              ]}
            >
              {opt.label}
            </Text>

            {showBadge ? (
              <View
                style={[
                  styles.badgePill,
                  {
                    backgroundColor: active
                      ? palette.accentSoft
                      : palette.surfaceContainer,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.badgeText,
                    {
                      color: active ? palette.accentText : palette.textMuted,
                    },
                  ]}
                >
                  {opt.badge}
                </Text>
              </View>
            ) : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  track: {
    flexDirection: 'row',
    borderRadius: RADII.control,
    borderWidth: 1,
    padding: 4,
    gap: 4,
    marginBottom: SPACING.md,
  },
  tab: {
    flex: 1,
    minHeight: 36,
    borderRadius: RADII.sm + 1,
    borderWidth: 1,
    borderColor: 'transparent',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 6,
    gap: 5,
    overflow: 'hidden',
  },
  activeTab: {},
  specularEdge: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
  },
  label: {
    fontSize: 12.5,
    flexShrink: 1,
  },
  badgePill: {
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    paddingHorizontal: 5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeText: {
    fontSize: 10.5,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
});
