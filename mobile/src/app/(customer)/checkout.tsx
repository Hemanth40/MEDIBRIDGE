import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Location from 'expo-location';
import { router, useLocalSearchParams } from 'expo-router';
import {
  CheckCircle2,
  CreditCard,
  Crosshair,
  FileText,
  Home,
  MapPin,
  Plus,
  ShoppingBag,
  Upload,
} from 'lucide-react-native';
import { customersApi } from '../../api/customersApi';
import { ordersApi } from '../../api/ordersApi';
import { prescriptionsApi } from '../../api/prescriptionsApi';
import { GlassCard } from '../../components/ui/GlassCard';
import { FormInput } from '../../components/ui/FormInput';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../components/ui/StateViews';
import { StatusPill } from '../../components/ui/StatusPill';
import { useToast } from '../../components/ui/ToastProvider';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../utils/format';

const BLOCKED_RX_STATUSES = new Set([
  'REJECTED',
  'CLARIFICATION_REQUIRED',
  'FAILED',
]);

export default function CustomerCheckoutScreen() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const params = useLocalSearchParams<{ selectedRxId?: string }>();

  const cartQuery = useQuery({
    queryKey: ['customer', 'cart'],
    queryFn: ordersApi.getCart,
  });
  const addressesQuery = useQuery({
    queryKey: ['customer', 'addresses'],
    queryFn: customersApi.listAddresses,
  });
  const rxQuery = useQuery({
    queryKey: ['customer', 'prescriptions'],
    queryFn: prescriptionsApi.listMine,
  });
  const policyQuery = useQuery({
    queryKey: ['orders', 'policy'],
    queryFn: ordersApi.getOrderPolicy,
  });
  const allowWithoutRx =
    policyQuery.data?.allow_orders_without_prescription ?? false;

  const [selectedAddressId, setSelectedAddressId] = useState('');
  const [selectedRxId, setSelectedRxId] = useState<string | null | undefined>(
    undefined
  );
  const [handoverMode, setHandoverMode] = useState<'DOORSTEP' | 'MEET_AT_LOCATION'>(
    'DOORSTEP'
  );
  const [meetLatDraft, setMeetLatDraft] = useState<string | null>(null);
  const [meetLngDraft, setMeetLngDraft] = useState<string | null>(null);
  const [meetLandmark, setMeetLandmark] = useState('');
  const [capturingGps, setCapturingGps] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<'COD' | 'GATEWAY'>('COD');

  const addresses = addressesQuery.data ?? [];
  const selectedAddr =
    addresses.find((a) => a.id === selectedAddressId) ??
    addresses.find((a) => a.is_default) ??
    addresses[0];
  const effectiveAddressId = selectedAddr?.id ?? '';
  const effectiveRxId =
    selectedRxId !== undefined ? selectedRxId ?? undefined : params.selectedRxId;
  const meetLat = meetLatDraft ?? selectedAddr?.latitude ?? '';
  const meetLng = meetLngDraft ?? selectedAddr?.longitude ?? '';

  const sortedRx = useMemo(() => {
    const list = rxQuery.data ?? [];
    return [...list].sort((a, b) => {
      const rank = (s: string, replaced?: string | null) => {
        if (replaced || BLOCKED_RX_STATUSES.has(s)) return 2;
        if (s === 'APPROVED') return 0;
        return 1;
      };
      return (
        rank(a.status, a.replaced_by_prescription_id) -
        rank(b.status, b.replaced_by_prescription_id)
      );
    });
  }, [rxQuery.data]);

  const checkoutMutation = useMutation({
    mutationFn: ordersApi.checkout,
    onSuccess: async (order) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customer', 'cart'] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'orders'] }),
      ]);
      showSuccess(`Order #${order.order_number} placed.`);
      router.replace({
        pathname: '/(customer)/order/[id]',
        params: { id: order.id },
      });
    },
    onError: (err) => showError(err, 'Unable to place order right now.'),
  });

  const handleUseCurrentGps = async () => {
    setCapturingGps(true);
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        showError(new Error('Location permission denied. Enter coordinates manually.'));
        return;
      }
      const pos = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      setMeetLatDraft(pos.coords.latitude.toFixed(6));
      setMeetLngDraft(pos.coords.longitude.toFixed(6));
      showSuccess('Meet-up GPS pin captured.');
    } catch (err) {
      showError(err, 'Unable to read GPS location.');
    } finally {
      setCapturingGps(false);
    }
  };

  const cart = cartQuery.data;

  const handlePlaceOrder = () => {
    if (!effectiveAddressId) {
      showError(new Error('Please select or add a delivery address.'));
      return;
    }
    if (cart?.requires_prescription && !effectiveRxId && !allowWithoutRx) {
      showError(new Error('Please attach or upload a prescription for Rx medicines.'));
      return;
    }
    if (handoverMode === 'MEET_AT_LOCATION') {
      const latRaw = meetLat.trim();
      const lngRaw = meetLng.trim();
      const decimalRe = /^-?\d+(?:\.\d+)?$/;
      const latNum = decimalRe.test(latRaw) ? Number(latRaw) : Number.NaN;
      const lngNum = decimalRe.test(lngRaw) ? Number(lngRaw) : Number.NaN;
      if (
        Number.isNaN(latNum) ||
        Number.isNaN(lngNum) ||
        latNum < -90 ||
        latNum > 90 ||
        lngNum < -180 ||
        lngNum > 180
      ) {
        showError(
          new Error(
            'Tap Use Current Location or enter valid decimal GPS coordinates for Meet at Location delivery.'
          )
        );
        return;
      }
    }
    checkoutMutation.mutate({
      delivery_address_id: effectiveAddressId,
      handover_mode: handoverMode,
      meet_latitude: handoverMode === 'MEET_AT_LOCATION' ? meetLat.trim() : undefined,
      meet_longitude: handoverMode === 'MEET_AT_LOCATION' ? meetLng.trim() : undefined,
      meet_landmark:
        handoverMode === 'MEET_AT_LOCATION' && meetLandmark.trim()
          ? meetLandmark.trim()
          : undefined,
      prescription_id: effectiveRxId,
      payment_method: paymentMethod,
    });
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={cartQuery.isRefetching || rxQuery.isRefetching}
        onRefresh={() => {
          void cartQuery.refetch();
          void addressesQuery.refetch();
          void rxQuery.refetch();
        }}
      >
        <ScreenHeader
          showBack
          backLabel="Cart"
          fallbackHref="/(customer)/(tabs)/cart"
          title="Checkout"
        />

        {cartQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={22} width="50%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={64} />
          </GlassCard>
        ) : cartQuery.isError ? (
          <ErrorStateView
            message="Could not load cart summary."
            onRetry={() => void cartQuery.refetch()}
          />
        ) : !cart || cart.items.length === 0 ? (
          <EmptyStateView
            icon={<ShoppingBag size={24} color={palette.accentPrimary} />}
            title="Your cart is empty"
            description="Add medicines from the catalogue before checking out."
            actionLabel="Browse Catalogue"
            onAction={() => router.replace('/(customer)/catalog')}
          />
        ) : (
          <>
            <View style={styles.sectionHeader}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                1. Delivery Address
              </Text>
              <Pressable onPress={() => router.push('/(customer)/addresses')}>
                <Text style={[styles.linkText, { color: palette.accentPrimary }]}>
                  Manage
                </Text>
              </Pressable>
            </View>

            {addressesQuery.isLoading ? (
              <GlassCard style={styles.card}>
                <SkeletonBox height={20} width="50%" style={{ marginBottom: 8 }} />
                <SkeletonBox height={16} width="80%" />
              </GlassCard>
            ) : addressesQuery.isError ? (
              <ErrorStateView
                message="Could not load saved addresses."
                onRetry={() => void addressesQuery.refetch()}
              />
            ) : addresses.length === 0 ? (
              <EmptyStateView
                icon={<MapPin size={24} color={palette.accentPrimary} />}
                title="No saved addresses"
                description="Add a delivery address before placing your order."
                actionLabel="Add Address"
                onAction={() => router.push('/(customer)/addresses')}
              />
            ) : (
              addresses.map((addr) => {
                const active = effectiveAddressId === addr.id;
                return (
                  <Pressable
                    key={addr.id}
                    onPress={() => {
                      setSelectedAddressId(addr.id);
                      setMeetLatDraft(null);
                      setMeetLngDraft(null);
                    }}
                  >
                    <GlassCard
                      elevated={active}
                      padding={SPACING.md}
                      style={styles.card}
                    >
                      <View style={styles.addrRow}>
                        <View style={{ flex: 1 }}>
                          <View style={styles.addrHeader}>
                            <Text style={[styles.addrLabel, { color: palette.textPrimary }]}>
                              {addr.label}
                            </Text>
                            {addr.is_default ? (
                              <StatusPill label="DEFAULT" tone="success" />
                            ) : null}
                          </View>
                          <Text style={[styles.addrText, { color: palette.textSecondary }]}>
                            {addr.recipient_name} · {addr.recipient_phone}
                          </Text>
                          <Text style={[styles.addrText, { color: palette.textSecondary }]}>
                            {addr.address_line1}, {addr.city} — {addr.postal_code}
                          </Text>
                        </View>
                        {active ? (
                          <CheckCircle2 size={20} color={palette.accentPrimary} />
                        ) : null}
                      </View>
                    </GlassCard>
                  </Pressable>
                );
              })
            )}

            <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
              2. Handover Preference
            </Text>
            <View style={styles.modeRow}>
              {(
                [
                  { id: 'DOORSTEP', label: 'Doorstep Delivery', Icon: Home },
                  { id: 'MEET_AT_LOCATION', label: 'Meet at Location', Icon: MapPin },
                ] as const
              ).map(({ id, label, Icon }) => {
                const active = handoverMode === id;
                return (
                  <Pressable
                    key={id}
                    onPress={() => setHandoverMode(id)}
                    style={[
                      styles.modeChip,
                      {
                        backgroundColor: active
                          ? palette.accentSoft
                          : palette.surfaceGlass,
                        borderColor: active
                          ? palette.borderStrong
                          : palette.borderSubtle,
                      },
                    ]}
                  >
                    <Icon
                      size={16}
                      color={active ? palette.accentPrimary : palette.textSecondary}
                    />
                    <Text
                      numberOfLines={1}
                      style={[
                        styles.modeText,
                        { flexShrink: 1, color: active ? palette.accentText : palette.textPrimary },
                      ]}
                    >
                      {label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {handoverMode === 'MEET_AT_LOCATION' ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.gpsSub, { color: palette.textSecondary }]}>
                  Set exact meeting coordinates for the rider:
                </Text>
                <PrimaryButton
                  title={capturingGps ? 'Locating...' : 'Use Current Location'}
                  variant="secondary"
                  size="sm"
                  loading={capturingGps}
                  leftIcon={<Crosshair size={14} color={palette.accentPrimary} />}
                  onPress={() => void handleUseCurrentGps()}
                  style={{ alignSelf: 'flex-start', marginBottom: SPACING.md }}
                />
                <View style={styles.twoCol}>
                  <View style={{ flex: 1 }}>
                    <FormInput
                      label="Meet Latitude"
                      value={meetLat}
                      onChangeText={setMeetLatDraft}
                      keyboardType="numeric"
                    />
                  </View>
                  <View style={{ flex: 1 }}>
                    <FormInput
                      label="Meet Longitude"
                      value={meetLng}
                      onChangeText={setMeetLngDraft}
                      keyboardType="numeric"
                    />
                  </View>
                </View>
                <FormInput
                  label="Meeting Landmark"
                  placeholder="e.g. Outside Hospital Main Gate"
                  value={meetLandmark}
                  onChangeText={setMeetLandmark}
                />
              </GlassCard>
            ) : null}

            <View style={styles.sectionHeader}>
              <Text
                style={[
                  styles.sectionTitle,
                  { color: palette.textPrimary, flex: 1, minWidth: 0, marginTop: 0, marginBottom: 0 },
                ]}
              >
                3. Prescription{' '}
                {cart.requires_prescription && !allowWithoutRx
                  ? '(Required)'
                  : '(Optional)'}
              </Text>
              <PrimaryButton
                title="Upload New"
                variant="secondary"
                size="sm"
                leftIcon={<Upload size={13} color={palette.accentPrimary} />}
                onPress={() =>
                  router.push({
                    pathname: '/(customer)/prescription-upload',
                    params: { returnTo: 'checkout' },
                  })
                }
              />
            </View>

            {rxQuery.isLoading ? (
              <GlassCard style={styles.card}>
                <SkeletonBox height={18} width="55%" style={{ marginBottom: 8 }} />
                <SkeletonBox height={14} width="75%" />
              </GlassCard>
            ) : rxQuery.isError ? (
              <ErrorStateView
                message="Could not load saved prescriptions."
                onRetry={() => void rxQuery.refetch()}
              />
            ) : sortedRx.length === 0 ? (
              <GlassCard padding={SPACING.md} style={styles.card}>
                <View style={styles.rxEmptyRow}>
                  <FileText size={18} color={palette.textSecondary} />
                  <Text style={[styles.addrText, { color: palette.textSecondary, flex: 1 }]}>
                    {cart.requires_prescription && !allowWithoutRx
                      ? 'Your cart includes Rx medicines. Upload a clear prescription scan or PDF to proceed.'
                      : 'Optional — attach a prescription now or order directly.'}
                  </Text>
                  <Pressable
                    onPress={() =>
                      router.push({
                        pathname: '/(customer)/prescription-upload',
                        params: { returnTo: 'checkout' },
                      })
                    }
                    style={[
                      styles.rxPlusBtn,
                      { backgroundColor: palette.accentPrimary },
                    ]}
                  >
                    <Plus size={16} color={palette.accentPrimaryText} />
                  </Pressable>
                </View>
              </GlassCard>
            ) : (
              sortedRx.map((rx) => {
                const blocked =
                  Boolean(rx.replaced_by_prescription_id) ||
                  BLOCKED_RX_STATUSES.has(rx.status);
                const selected = effectiveRxId === rx.id;
                return (
                  <Pressable
                    key={rx.id}
                    disabled={blocked}
                    onPress={() => setSelectedRxId(selected ? null : rx.id)}
                  >
                    <GlassCard
                      elevated={selected}
                      padding={SPACING.md}
                      style={[styles.card, blocked ? { opacity: 0.58 } : null]}
                    >
                      <View style={[styles.addrRow, { flexWrap: 'wrap' }]}>
                        <View style={{ flex: 1, minWidth: 160 }}>
                          <Text
                            style={[styles.addrLabel, { color: palette.textPrimary }]}
                            numberOfLines={1}
                          >
                            {rx.original_filename}
                          </Text>
                          <Text style={[styles.addrText, { color: palette.textSecondary }]}>
                            {rx.items.length} extracted item(s) · {formatDateTime(rx.created_at)}
                          </Text>
                          {rx.replaced_by_prescription_id ? (
                            <Text style={[styles.blockedNote, { color: palette.statusWarning }]}>
                              Superseded by newer replacement
                            </Text>
                          ) : BLOCKED_RX_STATUSES.has(rx.status) ? (
                            <Text style={[styles.blockedNote, { color: palette.statusDanger }]}>
                              Cannot attach ({humanizeStatus(rx.status)}) — upload replacement
                            </Text>
                          ) : null}
                        </View>
                        <StatusPill
                          label={humanizeStatus(rx.status)}
                          tone={getStatusTone(rx.status)}
                        />
                        {selected ? (
                          <CheckCircle2 size={20} color={palette.accentPrimary} />
                        ) : null}
                      </View>
                    </GlassCard>
                  </Pressable>
                );
              })
            )}

            <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
              4. Payment Method
            </Text>
            <View style={styles.paymentStack}>
              {(
                [
                  { id: 'COD', label: 'Cash on Delivery (COD)', sub: 'Pay upon verified OTP handover' },
                  { id: 'GATEWAY', label: 'Online Payment (UPI QR)', sub: 'Scan MediBridge UPI QR code & confirm payment' },
                ] as const
              ).map(({ id, label, sub }) => {
                const active = paymentMethod === id;
                return (
                  <Pressable
                    key={id}
                    onPress={() => setPaymentMethod(id)}
                    style={[
                      styles.payCard,
                      {
                        backgroundColor: active
                          ? palette.accentSoft
                          : palette.surfaceGlass,
                        borderColor: active
                          ? palette.borderStrong
                          : palette.borderSubtle,
                      },
                    ]}
                  >
                    <CreditCard
                      size={18}
                      color={active ? palette.accentPrimary : palette.textSecondary}
                    />
                    <View style={{ flex: 1 }}>
                      <Text
                        style={[
                          styles.modeText,
                          { color: active ? palette.accentText : palette.textPrimary },
                        ]}
                      >
                        {label}
                      </Text>
                      <Text style={[styles.addrText, { color: palette.textMuted }]}>
                        {sub}
                      </Text>
                    </View>
                    {active ? (
                      <CheckCircle2 size={18} color={palette.accentPrimary} />
                    ) : null}
                  </Pressable>
                );
              })}
            </View>

            <GlassCard elevated style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary, marginTop: 0 }]}>
                Order Summary ({cart.item_count} items)
              </Text>
              <View style={styles.sumRow}>
                <Text style={{ ...TYPOGRAPHY.body, color: palette.textSecondary }}>
                  Medicines Subtotal
                </Text>
                <Text style={{ ...TYPOGRAPHY.bodyMedium, color: palette.textPrimary }}>
                  {formatINR(cart.subtotal_amount)}
                </Text>
              </View>
              <View style={styles.sumRow}>
                <Text style={{ ...TYPOGRAPHY.body, color: palette.textSecondary }}>
                  Delivery Fee
                </Text>
                <Text style={{ ...TYPOGRAPHY.bodyMedium, color: palette.textPrimary }}>
                  {Number.parseFloat(cart.delivery_fee) === 0
                    ? 'FREE'
                    : formatINR(cart.delivery_fee)}
                </Text>
              </View>
              <View style={[styles.divider, { backgroundColor: palette.borderSubtle }]} />
              <View style={styles.sumRow}>
                <Text style={{ ...TYPOGRAPHY.h2, color: palette.textPrimary }}>
                  Payable Total
                </Text>
                <Text style={{ ...TYPOGRAPHY.h1, color: palette.accentText }}>
                  {formatINR(cart.total_amount)}
                </Text>
              </View>

              <PrimaryButton
                title="Place Order"
                size="lg"
                loading={checkoutMutation.isPending}
                onPress={handlePlaceOrder}
                style={{ marginTop: SPACING.md }}
              />
            </GlassCard>
          </>
        )}
      </KeyboardScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  sectionTitle: {
    ...TYPOGRAPHY.title,
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  linkText: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  card: { marginBottom: SPACING.sm },
  addrRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  addrHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  addrLabel: { ...TYPOGRAPHY.bodyMedium, fontWeight: '700', flex: 1 },
  addrText: { ...TYPOGRAPHY.caption },
  blockedNote: { ...TYPOGRAPHY.micro, marginTop: 4 },
  modeRow: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  modeChip: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 14,
    paddingHorizontal: SPACING.sm,
    borderRadius: RADII.md,
    borderWidth: 1,
  },
  modeText: { ...TYPOGRAPHY.bodyMedium, fontWeight: '600' },
  gpsSub: { ...TYPOGRAPHY.caption, marginBottom: SPACING.sm },
  twoCol: { flexDirection: 'row', gap: SPACING.sm },
  rxEmptyRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  rxPlusBtn: {
    width: 34,
    height: 34,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  paymentStack: { gap: SPACING.sm, marginBottom: SPACING.md },
  payCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    padding: SPACING.md,
    borderRadius: RADII.md,
    borderWidth: 1,
  },
  sumRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 6,
  },
  divider: { height: 1, marginVertical: SPACING.sm },
});
