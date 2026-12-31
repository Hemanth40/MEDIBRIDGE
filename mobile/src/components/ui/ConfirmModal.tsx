import React, { useState } from 'react';
import { Modal, StyleSheet, Text, View } from 'react-native';
import { BlurView } from 'expo-blur';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { FormInput } from './FormInput';
import { GlassCard } from './GlassCard';
import { PrimaryButton } from './PrimaryButton';

interface ConfirmModalProps {
  visible: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'destructive' | 'primary';
  requireTextInput?: boolean;
  inputLabel?: string;
  inputPlaceholder?: string;
  minInputLength?: number;
  loading?: boolean;
  onCancel: () => void;
  onConfirm: (textValue: string) => void;
}

export function ConfirmModal({
  visible,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  requireTextInput = false,
  inputLabel = 'Remarks / Reason',
  inputPlaceholder = 'Enter details...',
  minInputLength = 0,
  loading = false,
  onCancel,
  onConfirm,
}: ConfirmModalProps) {
  const { palette } = useTheme();
  const [textValue, setTextValue] = useState('');

  const handleCancel = () => {
    setTextValue('');
    onCancel();
  };

  const trimmed = textValue.trim();
  const inputInvalid =
    requireTextInput && trimmed.length < Math.max(1, minInputLength);

  const resolvedVariant = variant === 'primary' ? 'primary' : 'destructive';

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onShow={() => setTextValue('')}
      onRequestClose={handleCancel}
    >
      <View style={styles.backdrop}>
        <BlurView intensity={24} tint="dark" style={StyleSheet.absoluteFill} />
        <View style={[StyleSheet.absoluteFill, styles.scrim]} />

        <GlassCard variant="elevated" padding={SPACING.xl} style={styles.sheet}>
          <Text style={[TYPOGRAPHY.h2, styles.title, { color: palette.textPrimary }]}>
            {title}
          </Text>
          <Text style={[TYPOGRAPHY.body, styles.desc, { color: palette.textSecondary }]}>
            {description}
          </Text>

          {requireTextInput ? (
            <FormInput
              label={inputLabel}
              placeholder={inputPlaceholder}
              value={textValue}
              onChangeText={setTextValue}
              multiline
              numberOfLines={3}
              error={
                textValue.length > 0 && inputInvalid
                  ? `Minimum ${Math.max(1, minInputLength)} characters required`
                  : undefined
              }
            />
          ) : null}

          <View style={styles.row}>
            <PrimaryButton
              title={cancelLabel}
              variant="secondary"
              size="md"
              onPress={handleCancel}
              style={{ flex: 1 }}
              disabled={loading}
            />
            <PrimaryButton
              title={confirmLabel}
              variant={resolvedVariant}
              size="md"
              loading={loading}
              disabled={inputInvalid}
              onPress={() => onConfirm(trimmed)}
              style={{ flex: 1 }}
            />
          </View>
        </GlassCard>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    justifyContent: 'center',
    padding: SPACING.xl,
  },
  scrim: {
    backgroundColor: 'rgba(6, 12, 10, 0.56)',
  },
  sheet: {
    width: '100%',
    borderRadius: RADII.xl,
  },
  title: {
    marginBottom: 6,
  },
  desc: {
    marginBottom: SPACING.md,
  },
  row: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginTop: SPACING.sm,
  },
});
