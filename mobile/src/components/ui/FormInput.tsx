import React, { useState } from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  View,
} from 'react-native';
import { Eye, EyeOff } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

interface FormInputProps extends TextInputProps {
  label: string;
  error?: string;
  helperText?: string;
  leftIcon?: React.ReactNode;
  isPassword?: boolean;
}

export function FormInput({
  label,
  error,
  helperText,
  leftIcon,
  isPassword = false,
  style,
  ...rest
}: FormInputProps) {
  const { palette, mode } = useTheme();
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(isPassword);

  return (
    <View style={styles.wrapper}>
      <Text style={[TYPOGRAPHY.caption, styles.label, { color: palette.textSecondary }]}>
        {label}
      </Text>
      <View
        style={[
          styles.inputRow,
          {
            backgroundColor: focused ? palette.surfaceGlass : palette.surfaceInput,
            borderColor: error
              ? palette.statusDanger
              : focused
                ? palette.accentPrimary
                : palette.borderSubtle,
            borderWidth: error || focused ? 1.5 : 1,
          },
          focused && Platform.OS === 'ios'
            ? {
                shadowColor: palette.accentPrimary,
                shadowOffset: { width: 0, height: 2 },
                shadowOpacity: mode === 'dark' ? 0.18 : 0.08,
                shadowRadius: 6,
              }
            : null,
        ]}
      >
        {leftIcon ? <View style={styles.leftIcon}>{leftIcon}</View> : null}
        <TextInput
          placeholderTextColor={palette.textMuted}
          secureTextEntry={hidden}
          onFocus={(e) => {
            setFocused(true);
            rest.onFocus?.(e);
          }}
          onBlur={(e) => {
            setFocused(false);
            rest.onBlur?.(e);
          }}
          style={[TYPOGRAPHY.body, styles.input, { color: palette.textPrimary }, style]}
          {...rest}
        />
        {isPassword ? (
          <Pressable
            onPress={() => setHidden((prev) => !prev)}
            style={({ pressed }) => [
              styles.eyeButton,
              pressed ? { backgroundColor: palette.accentSoft } : null,
            ]}
            accessibilityLabel={hidden ? 'Show password' : 'Hide password'}
            hitSlop={6}
          >
            {hidden ? (
              <Eye size={17} color={palette.textSecondary} />
            ) : (
              <EyeOff size={17} color={palette.textSecondary} />
            )}
          </Pressable>
        ) : null}
      </View>
      {error ? (
        <Text style={[TYPOGRAPHY.caption, styles.error, { color: palette.statusDanger }]}>
          {error}
        </Text>
      ) : helperText ? (
        <Text style={[TYPOGRAPHY.caption, styles.helper, { color: palette.textMuted }]}>
          {helperText}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    marginBottom: SPACING.md,
  },
  label: {
    marginBottom: 6,
    fontWeight: '600',
  },
  inputRow: {
    minHeight: 46,
    borderRadius: RADII.control,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: SPACING.md,
  },
  leftIcon: {
    marginRight: SPACING.sm,
  },
  input: {
    flex: 1,
    paddingVertical: SPACING.sm + 2,
  },
  eyeButton: {
    width: 32,
    height: 32,
    borderRadius: RADII.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  error: {
    marginTop: 4,
  },
  helper: {
    marginTop: 4,
  },
});
