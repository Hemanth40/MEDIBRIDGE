import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { ArrowLeft, Moon, Sun } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { useSafeBack } from '../../utils/navigation';
import { NotificationBellButton } from './NotificationBellButton';
import { IconButton, PrimaryButton } from './PrimaryButton';

interface ScreenHeaderProps {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  showBack?: boolean;
  backLabel?: string;
  fallbackHref?: string;
  onBack?: () => void;
  showBell?: boolean;
  showThemeToggle?: boolean;
  rightSlot?: React.ReactNode;
}

export function ScreenHeader({
  eyebrow,
  title,
  subtitle,
  showBack = false,
  backLabel = 'Back',
  fallbackHref,
  onBack,
  showBell = false,
  showThemeToggle = false,
  rightSlot,
}: ScreenHeaderProps) {
  const { palette, mode, toggleTheme } = useTheme();
  const safeBack = useSafeBack(fallbackHref);

  const handleBack = () => {
    if (onBack) {
      onBack();
      return;
    }
    safeBack();
  };

  return (
    <View style={styles.wrapper}>
      {showBack ? (
        <View style={styles.topRow}>
          {backLabel && backLabel !== 'Back' ? (
            <PrimaryButton
              title={backLabel}
              variant="glass"
              size="sm"
              leftIcon={<ArrowLeft size={15} color={palette.textPrimary} strokeWidth={2.2} />}
              onPress={handleBack}
              accessibilityLabel={backLabel}
            />
          ) : (
            <IconButton
              icon={<ArrowLeft size={18} color={palette.textPrimary} strokeWidth={2.2} />}
              variant="glass"
              size="md"
              onPress={handleBack}
              accessibilityLabel={backLabel}
            />
          )}
        </View>
      ) : null}

      <View style={styles.mainRow}>
        <View style={styles.titleCol}>
          {eyebrow ? (
            <Text style={[TYPOGRAPHY.micro, styles.eyebrow, { color: palette.accentText }]}>
              {eyebrow}
            </Text>
          ) : null}
          <Text style={[TYPOGRAPHY.h1, styles.title, { color: palette.textPrimary }]}>
            {title}
          </Text>
          {subtitle ? (
            <Text style={[TYPOGRAPHY.body, styles.sub, { color: palette.textSecondary }]}>
              {subtitle}
            </Text>
          ) : null}
        </View>

        {showBell || showThemeToggle || rightSlot ? (
          <View style={styles.actions}>
            {showBell ? <NotificationBellButton /> : null}
            {showThemeToggle ? (
              <IconButton
                icon={
                  mode === 'dark' ? (
                    <Sun size={17} color={palette.textPrimary} strokeWidth={2} />
                  ) : (
                    <Moon size={17} color={palette.textPrimary} strokeWidth={2} />
                  )
                }
                variant="glass"
                size="md"
                onPress={toggleTheme}
                accessibilityLabel={
                  mode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
                }
              />
            ) : null}
            {rightSlot}
          </View>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    marginBottom: SPACING.lg,
  },
  topRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    minHeight: 40,
    marginBottom: SPACING.sm,
  },
  mainRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: SPACING.md,
  },
  titleCol: {
    flex: 1,
    minWidth: 0,
  },
  eyebrow: {
    fontWeight: '700',
    marginBottom: 4,
    textTransform: 'uppercase',
    letterSpacing: 0.7,
  },
  title: {
    fontSize: 25,
    lineHeight: 30,
    letterSpacing: -0.35,
  },
  sub: {
    marginTop: 4,
    fontSize: 13.5,
    lineHeight: 19,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingTop: 2,
  },
});
