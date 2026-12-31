import React, { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Rect } from 'react-native-svg';
import { CheckCircle2, QrCode, Smartphone } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { formatINR } from '../../utils/format';
import { GlassCard } from './GlassCard';
import { PrimaryButton } from './PrimaryButton';

interface UpiQrCardProps {
  orderNumber: string;
  amount: string | number;
  loading?: boolean;
  onConfirmPaymentSuccess: () => void;
}

const GRID = 21;

function isFinderCell(r: number, c: number): boolean | null {
  const inCorner = (rr: number, cc: number) => {
    if (rr < 0 || cc < 0 || rr >= 7 || cc >= 7) return null;
    if (rr === 0 || rr === 6 || cc === 0 || cc === 6) return true;
    if (rr >= 2 && rr <= 4 && cc >= 2 && cc <= 4) return true;
    return false;
  };
  return (
    inCorner(r, c) ??
    inCorner(r, c - (GRID - 7)) ??
    inCorner(r - (GRID - 7), c)
  );
}

function buildQrMatrix(payload: string): boolean[][] {
  let seed = 2166136261;
  for (let i = 0; i < payload.length; i++) {
    seed ^= payload.charCodeAt(i);
    seed = Math.imul(seed, 16777619);
  }
  const rows: boolean[][] = [];
  for (let r = 0; r < GRID; r++) {
    const row: boolean[] = [];
    for (let c = 0; c < GRID; c++) {
      const finder = isFinderCell(r, c);
      if (finder !== null) {
        row.push(finder);
        continue;
      }
      if (r === 6 || c === 6) {
        row.push((r + c) % 2 === 0);
        continue;
      }
      if (r >= 8 && r <= 12 && c >= 8 && c <= 12) {
        // Clean center reserve for crisp UPI icon stamp
        row.push(false);
        continue;
      }
      seed ^= seed << 13;
      seed ^= seed >>> 17;
      seed ^= seed << 5;
      row.push((seed & 1) === 1);
    }
    rows.push(row);
  }
  return rows;
}

export function UpiQrCard({
  orderNumber,
  amount,
  loading = false,
  onConfirmPaymentSuccess,
}: UpiQrCardProps) {
  const { palette } = useTheme();
  const upiUri = `upi://pay?pa=medibridge@upi&pn=MediBridge%20Pharmacy&am=${amount}&tn=${orderNumber}&cu=INR`;

  const matrix = useMemo(() => buildQrMatrix(upiUri), [upiUri]);
  const qrSize = 172;
  const cell = qrSize / GRID;

  return (
    <GlassCard elevated style={styles.card}>
      <View style={styles.headerRow}>
        <View style={[styles.iconWrap, { backgroundColor: palette.accentSoft }]}>
          <QrCode size={18} color={palette.accentPrimary} />
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={[styles.title, { color: palette.textPrimary }]}>
            Pay Online via UPI QR
          </Text>
          <Text style={[styles.subtitle, { color: palette.textSecondary }]}>
            Order #{orderNumber} · {formatINR(amount)}
          </Text>
        </View>
      </View>

      <View style={styles.qrStage}>
        <View style={styles.qrWhiteFrame}>
          <Svg width={qrSize} height={qrSize}>
            <Rect x={0} y={0} width={qrSize} height={qrSize} fill="#FFFFFF" />
            {matrix.map((row, r) =>
              row.map((on, c) =>
                on ? (
                  <Rect
                    key={`${r}-${c}`}
                    x={c * cell}
                    y={r * cell}
                    width={Math.ceil(cell)}
                    height={Math.ceil(cell)}
                    fill="#0D2421"
                  />
                ) : null
              )
            )}
          </Svg>
          <View style={styles.centerStamp}>
            <Text style={styles.centerStampText}>UPI</Text>
          </View>
        </View>

        <Text style={[styles.upiId, { color: palette.accentText }]}>
          medibridge@upi
        </Text>
        <View style={styles.appHintRow}>
          <Smartphone size={13} color={palette.textMuted} />
          <Text style={[styles.appHint, { color: palette.textMuted }]}>
            Demo QR preview · GPay · PhonePe · Paytm · BHIM
          </Text>
        </View>
      </View>

      <PrimaryButton
        title="Payment Success (Demo)"
        size="lg"
        loading={loading}
        leftIcon={<CheckCircle2 size={18} color={palette.accentPrimaryText} />}
        onPress={onConfirmPaymentSuccess}
      />
    </GlassCard>
  );
}

const styles = StyleSheet.create({
  card: {
    marginBottom: SPACING.md,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    marginBottom: SPACING.md,
  },
  iconWrap: {
    width: 38,
    height: 38,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    ...TYPOGRAPHY.title,
  },
  subtitle: {
    ...TYPOGRAPHY.caption,
    fontVariant: ['tabular-nums'],
    marginTop: 1,
  },
  qrStage: {
    alignItems: 'center',
    paddingVertical: SPACING.md,
    marginBottom: SPACING.md,
  },
  qrWhiteFrame: {
    padding: 14,
    borderRadius: RADII.lg,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: 'rgba(24, 28, 26, 0.10)',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  centerStamp: {
    position: 'absolute',
    backgroundColor: '#FFFFFF',
    paddingHorizontal: 6,
    paddingVertical: 3,
    borderRadius: 5,
    borderWidth: 1,
    borderColor: 'rgba(0, 67, 65, 0.25)',
  },
  centerStampText: {
    color: '#004341',
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 0.6,
  },
  upiId: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    marginTop: SPACING.sm + 2,
  },
  appHintRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    marginTop: 3,
  },
  appHint: {
    ...TYPOGRAPHY.micro,
  },
});
