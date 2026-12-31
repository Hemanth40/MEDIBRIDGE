import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { ChevronRight } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { GlassCard } from './GlassCard';

export interface SheetRowItem {
  key: string;
  icon: React.ReactNode;
  iconBg?: string;
  title: string;
  subtitle?: string;
  badgeText?: string;
  badgeBg?: string;
  badgeColor?: string;
  rightElement?: React.ReactNode;
  onPress?: () => void;
}

export function ActionSheetList({ items }: { items: SheetRowItem[] }) {
  const { palette, mode } = useTheme();

  return (
    <GlassCard variant="elevated" padding={0} style={styles.card}>
      {items.map((item, idx) => {
        const isLast = idx === items.length - 1;
        const inner = (
          <View
            style={[
              styles.row,
              !isLast
                ? {
                    borderBottomWidth: StyleSheet.hairlineWidth,
                    borderBottomColor: palette.divider,
                  }
                : null,
            ]}
          >
            <View
              style={[
                styles.iconBox,
                { backgroundColor: item.iconBg ?? palette.surfaceLow },
              ]}
            >
              {item.icon}
            </View>

            <View style={styles.textCol}>
              <Text
                style={[TYPOGRAPHY.bodyMedium, { color: palette.textPrimary, fontWeight: '600' }]}
                numberOfLines={1}
              >
                {item.title}
              </Text>
              {item.subtitle ? (
                <Text
                  style={[TYPOGRAPHY.caption, { color: palette.textSecondary, marginTop: 1 }]}
                  numberOfLines={2}
                >
                  {item.subtitle}
                </Text>
              ) : null}
            </View>

            {item.badgeText ? (
              <View
                style={[
                  styles.badge,
                  { backgroundColor: item.badgeBg ?? palette.accentSoft },
                ]}
              >
                <Text
                  style={[
                    styles.badgeText,
                    { color: item.badgeColor ?? palette.accentText },
                  ]}
                  numberOfLines={1}
                >
                  {item.badgeText}
                </Text>
              </View>
            ) : null}

            {item.rightElement !== undefined ? (
              item.rightElement
            ) : item.onPress ? (
              <ChevronRight size={17} color={palette.textMuted} />
            ) : null}
          </View>
        );

        if (!item.onPress) {
          return <View key={item.key}>{inner}</View>;
        }

        return (
          <Pressable
            key={item.key}
            onPress={item.onPress}
            style={({ pressed }) =>
              pressed
                ? {
                    backgroundColor:
                      mode === 'dark'
                        ? 'rgba(255, 255, 255, 0.04)'
                        : 'rgba(24, 28, 26, 0.03)',
                  }
                : null
            }
          >
            {inner}
          </Pressable>
        );
      })}
    </GlassCard>
  );
}

const styles = StyleSheet.create({
  card: {
    borderRadius: RADII.lg,
    marginBottom: SPACING.md,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: SPACING.md + 2,
    paddingVertical: SPACING.md + 1,
    gap: SPACING.md,
  },
  iconBox: {
    width: 36,
    height: 36,
    borderRadius: RADII.sm + 2,
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  textCol: {
    flex: 1,
    minWidth: 0,
  },
  badge: {
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADII.pill,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
});
