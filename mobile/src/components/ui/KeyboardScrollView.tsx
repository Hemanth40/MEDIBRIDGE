import React from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  RefreshControl,
  ScrollView,
  ScrollViewProps,
} from 'react-native';
import { useTheme } from '../../theme/ThemeContext';

interface KeyboardScrollViewProps extends ScrollViewProps {
  children: React.ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
}

export function KeyboardScrollView({
  children,
  refreshing = false,
  onRefresh,
  contentContainerStyle,
  ...rest
}: KeyboardScrollViewProps) {
  const { palette } = useTheme();

  return (
    <KeyboardAvoidingView
      style={{ flex: 1 }}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <ScrollView
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={
          onRefresh ? (
            <RefreshControl
              refreshing={refreshing}
              onRefresh={onRefresh}
              tintColor={palette.accentPrimary}
              colors={[palette.accentPrimary]}
            />
          ) : undefined
        }
        contentContainerStyle={contentContainerStyle}
        {...rest}
      >
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
