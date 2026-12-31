import React, { useRef, useState } from 'react';
import {
  GestureResponderEvent,
  Modal,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { GlassCard } from './GlassCard';
import { PrimaryButton } from './PrimaryButton';

const BASE64_CHARS =
  'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

function encodeAsciiBase64(input: string): string {
  let out = '';
  for (let i = 0; i < input.length; i += 3) {
    const b1 = input.charCodeAt(i) & 0xff;
    const hasB2 = i + 1 < input.length;
    const hasB3 = i + 2 < input.length;
    const b2 = hasB2 ? input.charCodeAt(i + 1) & 0xff : 0;
    const b3 = hasB3 ? input.charCodeAt(i + 2) & 0xff : 0;
    const triplet = (b1 << 16) | (b2 << 8) | b3;
    out += BASE64_CHARS[(triplet >> 18) & 0x3f];
    out += BASE64_CHARS[(triplet >> 12) & 0x3f];
    out += hasB2 ? BASE64_CHARS[(triplet >> 6) & 0x3f] : '=';
    out += hasB3 ? BASE64_CHARS[triplet & 0x3f] : '=';
  }
  return out;
}

export function SignaturePadModal({
  visible,
  onCancel,
  onSave,
}: {
  visible: boolean;
  onCancel: () => void;
  onSave: (signatureBase64: string) => void;
}) {
  const { palette } = useTheme();
  const [paths, setPaths] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string>('');
  const currentPathRef = useRef<string>('');

  const handleGrant = (evt: GestureResponderEvent) => {
    const { locationX, locationY } = evt.nativeEvent;
    const cmd = `M${locationX.toFixed(1)},${locationY.toFixed(1)}`;
    currentPathRef.current = cmd;
    setActivePath(cmd);
  };

  const handleMove = (evt: GestureResponderEvent) => {
    const { locationX, locationY } = evt.nativeEvent;
    const cmd = `${currentPathRef.current} L${locationX.toFixed(1)},${locationY.toFixed(1)}`;
    currentPathRef.current = cmd;
    setActivePath(cmd);
  };

  const handleRelease = () => {
    if (currentPathRef.current) {
      const done = currentPathRef.current;
      setPaths((prev) => [...prev, done]);
    }
    currentPathRef.current = '';
    setActivePath('');
  };

  const handleClear = () => {
    currentPathRef.current = '';
    setActivePath('');
    setPaths([]);
  };

  const handleClose = () => {
    handleClear();
    onCancel();
  };

  const handleConfirm = () => {
    if (paths.length === 0) return;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180">${paths
      .map(
        (d) =>
          `<path d="${d}" stroke="#0E9F6E" stroke-width="2.5" fill="none" stroke-linecap="round" />`
      )
      .join('')}</svg>`;
    handleClear();
    onSave(encodeAsciiBase64(svg));
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={handleClose}>
      <View style={styles.backdrop}>
        <GlassCard elevated blurred style={styles.sheet}>
          <Text style={[styles.title, { color: palette.textPrimary }]}>
            Receiver Signature (Optional)
          </Text>
          <Text style={[styles.sub, { color: palette.textSecondary }]}>
            Ask the recipient to sign inside the box below before verifying OTP.
          </Text>

          <View
            onStartShouldSetResponder={() => true}
            onMoveShouldSetResponder={() => true}
            onResponderGrant={handleGrant}
            onResponderMove={handleMove}
            onResponderRelease={handleRelease}
            style={[
              styles.canvas,
              {
                backgroundColor: palette.surfaceInput,
                borderColor: palette.borderStrong,
              },
            ]}
          >
            <Svg width="100%" height="100%" viewBox="0 0 320 180">
              {paths.map((d, i) => (
                <Path
                  key={i}
                  d={d}
                  stroke={palette.accentPrimary}
                  strokeWidth={2.5}
                  fill="none"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ))}
              {activePath ? (
                <Path
                  d={activePath}
                  stroke={palette.accentPrimary}
                  strokeWidth={2.5}
                  fill="none"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ) : null}
            </Svg>
          </View>

          <View style={styles.row}>
            <PrimaryButton
              title="Clear"
              variant="secondary"
              onPress={handleClear}
              style={{ flex: 1, minHeight: 42 }}
            />
            <PrimaryButton
              title="Cancel"
              variant="secondary"
              onPress={onCancel}
              style={{ flex: 1, minHeight: 42 }}
            />
            <PrimaryButton
              title="Attach"
              disabled={paths.length === 0}
              onPress={handleConfirm}
              style={{ flex: 1, minHeight: 42 }}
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
    backgroundColor: 'rgba(2, 10, 8, 0.78)',
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  sheet: { width: '100%' },
  title: { ...TYPOGRAPHY.h2, marginBottom: 4 },
  sub: { ...TYPOGRAPHY.caption, marginBottom: SPACING.md },
  canvas: {
    height: 180,
    borderRadius: RADII.md,
    borderWidth: 1,
    overflow: 'hidden',
    marginBottom: SPACING.md,
  },
  row: { flexDirection: 'row', gap: SPACING.sm },
});
