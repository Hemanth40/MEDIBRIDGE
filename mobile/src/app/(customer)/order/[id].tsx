import React, { useCallback } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  FileText,
  KeyRound,
  Package,
  Phone,
  RefreshCw,
  ShieldCheck,
  Store,
  Truck,
  Upload,
  Wifi,
  WifiOff,
} from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { ordersApi } from '../../../api/ordersApi';
import { paymentsApi } from '../../../api/paymentsApi';
import { prescriptionsApi } from '../../../api/prescriptionsApi';
import { MediBridgeMap } from '../../../components/maps/MediBridgeMap';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { UpiQrCard } from '../../../components/ui/UpiQrCard';
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { Fulfilment } from '../../../types/commerce';
import { DeliverySummary } from '../../../types/delivery';
import {
  formatDateTime,
  formatINR,
  getStatusTone,
  humanizeStatus,
} from '../../../utils/format';

const NON_CANCELLABLE_STATUSES = new Set([
  'OUT_FOR_DELIVERY',
  'COMPLETED',
  'CANCELLED',
  'REJECTED',
  'REFUND_PENDING',
  'REFUNDED',
]);

function PackageCard({
  pkg,
  deliv,
  orderId,
}: {
  pkg: Fulfilment;
  deliv?: DeliverySummary;
  orderId: string;
}) {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const shouldLoadOtp = Boolean(
    deliv &&
      ['IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD'].includes(deliv.status)
  );

  const otpQuery = useQuery({
    queryKey: ['customer', 'pod-otp', orderId, pkg.id],
    queryFn: () => deliveryApi.getPackagePodOtp(orderId, pkg.id),
    enabled: shouldLoadOtp,
  });

  const routeQuery = useQuery({
    queryKey: ['customer', 'delivery-route', deliv?.id],
    queryFn: () => deliveryApi.getDeliveryRoute(deliv!.id),
    enabled: Boolean(deliv?.id),
  });

  const regenOtpMutation = useMutation({
    mutationFn: () => deliveryApi.regeneratePackagePodOtp(orderId, pkg.id),
    onSuccess: (updatedOtp) => {
      queryClient.setQueryData(['customer', 'pod-otp', orderId, pkg.id], updatedOtp);
      showSuccess('Generated a fresh 6-digit Proof-of-Delivery OTP.');
    },
    onError: (err) => showError(err, 'Unable to regenerate OTP.'),
  });

  const route = routeQuery.data;
  const riderLat =
    deliv?.last_known_latitude != null
      ? Number.parseFloat(deliv.last_known_latitude)
      : route?.last_known_latitude != null
        ? Number.parseFloat(route.last_known_latitude)
        : null;
  const riderLng =
    deliv?.last_known_longitude != null
      ? Number.parseFloat(deliv.last_known_longitude)
      : route?.last_known_longitude != null
        ? Number.parseFloat(route.last_known_longitude)
        : null;

  return (
    <View style={styles.pkgGroup}>
      {/* 1. Concise Package & Medicines Card */}
      <GlassCard elevated style={styles.card}>
        <View style={[styles.rowBetween, { flexWrap: 'wrap' }]}>
          <View style={[styles.pkgHeader, { minWidth: 165 }]}>
            {pkg.source_type === 'HUB' ? (
              <Building2 size={18} color={palette.accentPrimary} />
            ) : (
              <Store size={18} color={palette.statusInfo} />
            )}
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text
                numberOfLines={2}
                style={[styles.pkgTitle, { color: palette.textPrimary }]}
              >
                {pkg.package_code} ·{' '}
                {pkg.source_type === 'HUB'
                  ? 'Central Hub'
                  : pkg.partner_pharmacy_name ?? pkg.location_name}
              </Text>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                Direct dispatch · {formatINR(pkg.package_subtotal)}
              </Text>
            </View>
          </View>
          <StatusPill
            label={humanizeStatus(pkg.status)}
            tone={getStatusTone(pkg.status)}
          />
        </View>

        <View style={[styles.itemsList, { borderTopColor: palette.divider }]}>
          {pkg.items.map((item) => (
            <View key={item.id} style={styles.itemRow}>
              <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                • {item.medicine_name} ({item.strength}) × {item.quantity}
              </Text>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {formatINR(item.unit_price)}
              </Text>
            </View>
          ))}
        </View>

        {pkg.failure_reason ? (
          <View style={[styles.banner, { backgroundColor: palette.statusDangerSoft, marginTop: SPACING.sm }]}>
            <AlertTriangle size={15} color={palette.statusDanger} />
            <Text style={[styles.bannerText, { color: palette.statusDanger }]}>
              {pkg.failure_reason}
            </Text>
          </View>
        ) : null}
      </GlassCard>

      {/* 2. Separate Rider & OTP Proof Card */}
      {deliv ? (
        <GlassCard style={styles.card}>
          <View style={styles.rowBetween}>
            <View style={[styles.driverTitleRow, { flex: 1, minWidth: 0 }]}>
              <Truck size={16} color={palette.accentPrimary} />
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text
                  numberOfLines={1}
                  style={[styles.driverName, { color: palette.textPrimary }]}
                >
                  {deliv.driver_name ?? 'Delivery Partner Assigned'}
                </Text>
                <Text numberOfLines={1} style={[styles.meta, { color: palette.textSecondary }]}>
                  {deliv.driver_vehicle ?? 'Assigned Courier'}
                  {deliv.driver_phone ? ` · ${deliv.driver_phone}` : ''}
                </Text>
              </View>
            </View>
            {deliv.driver_phone ? (
              <PrimaryButton
                title="Call"
                variant="secondary"
                size="sm"
                leftIcon={<Phone size={13} color={palette.accentPrimary} />}
                onPress={() =>
                  void Linking.openURL(`tel:${deliv.driver_phone}`).catch(() =>
                    showError(new Error('Phone dialer is unavailable on this device.'))
                  )
                }
              />
            ) : null}
          </View>

          {shouldLoadOtp && otpQuery.data ? (
            <View
              style={[
                styles.otpBox,
                {
                  backgroundColor: palette.accentSoft,
                  borderColor: palette.borderStrong,
                },
              ]}
            >
              <View style={styles.rowBetween}>
                <View style={styles.otpHeader}>
                  <KeyRound size={15} color={palette.accentPrimary} />
                  <Text style={[styles.otpLabel, { color: palette.accentText }]}>
                    Proof-of-Delivery OTP
                  </Text>
                </View>
                <Pressable
                  onPress={() => regenOtpMutation.mutate()}
                  disabled={regenOtpMutation.isPending}
                  style={styles.regenBtn}
                >
                  <RefreshCw size={13} color={palette.accentPrimary} />
                  <Text style={[styles.regenText, { color: palette.accentPrimary }]}>
                    Regenerate
                  </Text>
                </Pressable>
              </View>
              <Text style={[styles.otpCode, { color: palette.textPrimary }]}>
                {otpQuery.data.otp.split('').join(' ')}
              </Text>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                Share this code only after receiving your package · Attempts{' '}
                {otpQuery.data.attempts_used}/{otpQuery.data.max_attempts} · Expires{' '}
                {formatDateTime(otpQuery.data.expires_at)}
              </Text>
              {otpQuery.data.locked_until ? (
                <Text style={[styles.meta, { color: palette.statusDanger, marginTop: 4 }]}>
                  OTP temporarily locked after wrong attempts until{' '}
                  {formatDateTime(otpQuery.data.locked_until)}
                </Text>
              ) : null}
            </View>
          ) : null}

          {deliv.pod_verified ? (
            <View
              style={[
                styles.banner,
                { backgroundColor: palette.statusSuccessSoft, marginTop: SPACING.sm },
              ]}
            >
              <CheckCircle2 size={15} color={palette.statusSuccess} />
              <Text style={[styles.bannerText, { color: palette.statusSuccess }]}>
                OTP Proof of Delivery verified on {formatDateTime(deliv.delivered_at)}
              </Text>
            </View>
          ) : null}
        </GlassCard>
      ) : (
        <GlassCard padding={SPACING.md} style={styles.card}>
          <View style={styles.driverTitleRow}>
            <Clock size={15} color={palette.textMuted} />
            <Text style={[styles.bannerText, { color: palette.textSecondary }]}>
              Awaiting delivery rider assignment for this package.
            </Text>
          </View>
        </GlassCard>
      )}

      {/* 3. Dedicated In-App Live Route Preview (opens /live-map inside MediBridge) */}
      {deliv ? (
        <View style={styles.card}>
          <MediBridgeMap
            pickupLat={Number.parseFloat(deliv.pickup_latitude)}
            pickupLng={Number.parseFloat(deliv.pickup_longitude)}
            pickupLabel={deliv.pickup_name}
            pickupType={deliv.pickup_type}
            dropLat={Number.parseFloat(deliv.drop_latitude)}
            dropLng={Number.parseFloat(deliv.drop_longitude)}
            dropLabel={deliv.drop_label}
            riderLat={riderLat}
            riderLng={riderLng}
            lastLocationAt={deliv.last_location_at ?? route?.last_location_at}
            locationStale={deliv.location_stale}
            geometryCoordinates={route?.geometry_coordinates}
            distanceMeters={deliv.estimated_distance_m ?? route?.distance_m}
            durationSeconds={deliv.estimated_duration_s ?? route?.duration_s}
            routeSource={route?.route_source}
            deliveryId={deliv.id}
            orderId={orderId}
            compact
            height={155}
          />
        </View>
      ) : null}

      {/* 4. Separate Delivery Timeline Card */}
      {deliv && deliv.events.length > 0 ? (
        <GlassCard style={styles.card}>
          <Text style={[styles.timelineHeading, { color: palette.textSecondary }]}>
            DELIVERY TIMELINE · {humanizeStatus(deliv.status)}
          </Text>
          {deliv.events.map((evt) => (
            <View key={evt.id} style={styles.timelineRow}>
              <View
                style={[
                  styles.timelineDot,
                  { backgroundColor: palette.accentPrimary },
                ]}
              />
              <View style={{ flex: 1 }}>
                <Text style={[styles.timelineTitle, { color: palette.textPrimary }]}>
                  {humanizeStatus(evt.event_type)}
                </Text>
                <Text style={[styles.timelineMeta, { color: palette.textMuted }]}>
                  {formatDateTime(evt.created_at)}
                  {evt.metadata_json?.reason
                    ? ` · ${String(evt.metadata_json.reason)}`
                    : ''}
                </Text>
              </View>
            </View>
          ))}
        </GlassCard>
      ) : null}
    </View>
  );
}

export default function CustomerOrderDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [confirmCancel, setConfirmCancel] = React.useState(false);

  const orderQuery = useQuery({
    queryKey: ['customer', 'order', id],
    queryFn: () => ordersApi.getOrder(id),
    enabled: Boolean(id),
  });

  const deliveriesQuery = useQuery({
    queryKey: ['customer', 'order-deliveries', id],
    queryFn: () => deliveryApi.listOrderDeliveries(id),
    enabled: Boolean(id),
  });

  const billingQuery = useQuery({
    queryKey: ['customer', 'order-billing', id],
    queryFn: () => paymentsApi.getOrderBilling(id),
    enabled: Boolean(id),
  });

  const order = orderQuery.data;

  const linkedRxQuery = useQuery({
    queryKey: ['customer', 'prescription', order?.prescription_id],
    queryFn: () => prescriptionsApi.getDetail(order!.prescription_id!),
    enabled: Boolean(order?.prescription_id),
  });

  const attachableRxQuery = useQuery({
    queryKey: ['customer', 'prescriptions'],
    queryFn: prescriptionsApi.listMine,
    enabled: Boolean(
      order &&
        order.requires_prescription &&
        !order.prescription_id &&
        !NON_CANCELLABLE_STATUSES.has(order.status)
    ),
  });

  const handleWsEvent = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['customer', 'order', id] }),
      queryClient.invalidateQueries({ queryKey: ['customer', 'order-deliveries', id] }),
      queryClient.invalidateQueries({ queryKey: ['customer', 'order-billing', id] }),
      queryClient.invalidateQueries({ queryKey: ['customer', 'pod-otp', id] }),
      queryClient.invalidateQueries({ queryKey: ['customer', 'prescription'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  }, [queryClient, id]);

  const shouldConnectWs = Boolean(
    id && order && !['COMPLETED', 'CANCELLED', 'REFUNDED', 'REJECTED'].includes(order.status)
  );
  const { connected: wsConnected } = useDeliveryWebSocket(
    shouldConnectWs ? `order:${id}` : null,
    handleWsEvent
  );

  const attachRxMutation = useMutation({
    mutationFn: (rxId: string) => prescriptionsApi.attachToOrder(id, rxId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customer', 'order', id] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'prescription'] }),
      ]);
      showSuccess('Prescription linked to this order.');
    },
    onError: (err) => showError(err, 'Unable to attach prescription.'),
  });

  const simulatePayMutation = useMutation({
    mutationFn: () =>
      paymentsApi.simulateSuccess(id, `mobile-upi-${id}-${Date.now()}`),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customer', 'order', id] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'order-billing', id] }),
      ]);
      showSuccess('UPI online payment confirmed.');
    },
    onError: (err) => showError(err, 'Unable to complete UPI payment.'),
  });

  const cancelMutation = useMutation({
    mutationFn: (reason: string) => ordersApi.cancelOrder(id, reason),
    onSuccess: async () => {
      setConfirmCancel(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customer', 'order', id] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'orders'] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'order-deliveries', id] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'order-billing', id] }),
      ]);
      showSuccess('Order cancelled.');
    },
    onError: (err) => showError(err, 'Unable to cancel this order.'),
  });

  const deliveryByFulfilment = new Map<string, DeliverySummary>(
    (deliveriesQuery.data ?? []).map((d) => [d.fulfilment_id, d])
  );

  const hasActiveTransit = Boolean(
    order?.fulfilments?.some((f) => ['PICKED_UP', 'OUT_FOR_DELIVERY'].includes(f.status)) ||
      (deliveriesQuery.data ?? []).some((d) =>
        ['PICKED_UP', 'IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD'].includes(d.status)
      )
  );
  const canCancel = Boolean(
    order && !NON_CANCELLABLE_STATUSES.has(order.status) && !hasActiveTransit
  );
  const linkedRx = linkedRxQuery.data;
  const linkedRxNeedsReplace = Boolean(
    linkedRx &&
      !linkedRx.replaced_by_prescription_id &&
      ['CLARIFICATION_REQUIRED', 'REJECTED', 'FAILED'].includes(linkedRx.status)
  );
  const attachableRxOptions = (attachableRxQuery.data ?? []).filter(
    (r) =>
      !r.replaced_by_prescription_id &&
      !['REJECTED', 'CLARIFICATION_REQUIRED', 'FAILED'].includes(r.status)
  );
  const needsOnlinePay = Boolean(
    order &&
      order.payment_method !== 'COD' &&
      order.payment_status === 'PENDING' &&
      !['CANCELLED', 'REJECTED', 'REFUNDED'].includes(order.status)
  );

  const handleRefresh = () => {
    void Promise.all([
      orderQuery.refetch(),
      deliveriesQuery.refetch(),
      billingQuery.refetch(),
    ]);
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={orderQuery.isRefetching || deliveriesQuery.isRefetching}
        onRefresh={handleRefresh}
      >
        <ScreenHeader
          showBack
          backLabel="Orders"
          fallbackHref="/(customer)/(tabs)/orders"
          title={order ? `Order #${order.order_number}` : 'Order Tracking'}
          rightSlot={
            shouldConnectWs ? (
              <View
                style={[
                  styles.wsPill,
                  {
                    backgroundColor: wsConnected
                      ? palette.statusSuccessSoft
                      : palette.surfaceSubtle,
                  },
                ]}
              >
                {wsConnected ? (
                  <Wifi size={13} color={palette.statusSuccess} />
                ) : (
                  <WifiOff size={13} color={palette.textMuted} />
                )}
                <Text
                  style={[
                    styles.wsText,
                    {
                      color: wsConnected ? palette.statusSuccess : palette.textMuted,
                    },
                  ]}
                >
                  {wsConnected ? 'Live' : 'Sync'}
                </Text>
              </View>
            ) : undefined
          }
        />

        {orderQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={24} width="60%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={180} />
          </GlassCard>
        ) : orderQuery.isError || !order ? (
          <ErrorStateView
            message="Could not load order tracking details."
            onRetry={handleRefresh}
          />
        ) : (
          <>
            <GlassCard elevated style={styles.card}>
              <View style={styles.rowBetween}>
                <View style={[styles.statusRow, { flex: 1, minWidth: 0 }]}>
                  <Package size={18} color={palette.accentPrimary} />
                  <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                    Order Summary
                  </Text>
                </View>
                <StatusPill
                  label={humanizeStatus(order.status)}
                  tone={getStatusTone(order.status)}
                />
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {formatDateTime(order.created_at)} ·{' '}
                {order.handover_mode === 'MEET_AT_LOCATION'
                  ? `Meet at Location${order.meet_landmark ? ` (${order.meet_landmark})` : ''}`
                  : 'Doorstep Delivery'}
              </Text>
              <Text style={[styles.meta, { color: palette.textMuted }]}>
                {order.payment_method} ({humanizeStatus(order.payment_status)})
                {order.requires_prescription
                  ? order.prescription_id
                    ? ' · Prescription Linked'
                    : ' · Rx Order'
                  : ' · OTC'}
              </Text>

              {order.cancellation_reason ? (
                <View
                  style={[
                    styles.banner,
                    { backgroundColor: palette.statusDangerSoft, marginTop: SPACING.sm },
                  ]}
                >
                  <AlertTriangle size={15} color={palette.statusDanger} />
                  <Text style={[styles.bannerText, { color: palette.statusDanger }]}>
                    Reason: {order.cancellation_reason}
                  </Text>
                </View>
              ) : null}
            </GlassCard>

            {order.needs_intervention ? (
              <GlassCard style={styles.card}>
                <View style={[styles.banner, { backgroundColor: palette.statusWarningSoft }]}>
                  <AlertTriangle size={16} color={palette.statusWarning} />
                  <Text style={[styles.bannerText, { color: palette.statusWarning }]}>
                    Pharmacist intervention active:{' '}
                    {order.intervention_reason ?? 'Reviewing stock & partner pharmacy options.'}
                  </Text>
                </View>
              </GlassCard>
            ) : order.status === 'AWAITING_PHARMACIST' ||
              order.status === 'PENDING_REVIEW' ? (
              <GlassCard style={styles.card}>
                <View style={[styles.banner, { backgroundColor: palette.statusInfoSoft }]}>
                  <ShieldCheck size={16} color={palette.statusInfo} />
                  <Text style={[styles.bannerText, { color: palette.statusInfo }]}>
                    A licensed MediBridge pharmacist is reviewing your order before stock reservation & dispatch.
                  </Text>
                </View>
              </GlassCard>
            ) : null}

            {linkedRxNeedsReplace && linkedRx ? (
              <GlassCard elevated style={styles.card}>
                <View style={[styles.banner, { backgroundColor: palette.statusWarningSoft }]}>
                  <AlertTriangle size={16} color={palette.statusWarning} />
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.bannerText, { color: palette.statusWarning, fontWeight: '700' }]}>
                      Prescription {humanizeStatus(linkedRx.status)}
                    </Text>
                    {linkedRx.reviews[0]?.remarks ? (
                      <Text style={[styles.meta, { color: palette.textPrimary }]}>
                        Pharmacist note: {linkedRx.reviews[0].remarks}
                      </Text>
                    ) : null}
                  </View>
                </View>
                <PrimaryButton
                  title="Upload Replacement Prescription"
                  variant="secondary"
                  size="sm"
                  leftIcon={<Upload size={14} color={palette.accentPrimary} />}
                  onPress={() =>
                    router.push({
                      pathname: '/(customer)/prescription-upload',
                      params: { replaceId: linkedRx.id },
                    })
                  }
                  style={{ marginTop: SPACING.sm }}
                />
              </GlassCard>
            ) : order.requires_prescription &&
              !order.prescription_id &&
              !['CANCELLED', 'REJECTED', 'REFUNDED', 'COMPLETED'].includes(order.status) ? (
              <GlassCard style={styles.card}>
                <View style={[styles.statusRow, { marginBottom: SPACING.xs }]}>
                  <FileText size={16} color={palette.accentPrimary} />
                  <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                    Prescription Attachment
                  </Text>
                </View>
                <Text style={[styles.meta, { color: palette.textSecondary, marginBottom: SPACING.sm }]}>
                  Attach an existing prescription or upload a new scan for faster pharmacist review.
                </Text>
                {attachableRxOptions.slice(0, 3).map((rxOpt) => (
                  <PrimaryButton
                    key={rxOpt.id}
                    title={`Attach ${rxOpt.original_filename}`}
                    variant="secondary"
                    size="sm"
                    loading={attachRxMutation.isPending}
                    onPress={() => attachRxMutation.mutate(rxOpt.id)}
                    style={{ marginBottom: SPACING.xs }}
                  />
                ))}
                <PrimaryButton
                  title="Upload New Prescription"
                  variant="primary"
                  size="sm"
                  leftIcon={<Upload size={14} color={palette.accentPrimaryText} />}
                  onPress={() => router.push('/(customer)/prescription-upload')}
                />
              </GlassCard>
            ) : null}

            {needsOnlinePay ? (
              <UpiQrCard
                orderNumber={order.order_number}
                amount={order.total_amount}
                loading={simulatePayMutation.isPending}
                onConfirmPaymentSuccess={() => simulatePayMutation.mutate()}
              />
            ) : null}

            {order.fulfilments && order.fulfilments.length > 0 ? (
              <>
                <Text style={[styles.groupTitle, { color: palette.textPrimary }]}>
                  Fulfilment Packages ({order.fulfilments.length})
                </Text>
                {order.fulfilments.map((pkg) => (
                  <PackageCard
                    key={pkg.id}
                    pkg={pkg}
                    deliv={deliveryByFulfilment.get(pkg.id)}
                    orderId={order.id}
                  />
                ))}
              </>
            ) : null}

            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary, marginBottom: SPACING.sm }]}>
                Order Items & Bill
              </Text>
              {order.items.map((item) => (
                <View key={item.id} style={styles.itemRow}>
                  <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                    {item.medicine_name_snapshot} ({item.strength_snapshot}) × {item.quantity}
                  </Text>
                  <Text style={[styles.meta, { color: palette.textPrimary }]}>
                    {formatINR(item.line_total)}
                  </Text>
                </View>
              ))}
              <View style={[styles.divider, { backgroundColor: palette.borderSubtle }]} />
              <View style={styles.itemRow}>
                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                  Subtotal + Delivery
                </Text>
                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                  {formatINR(order.subtotal_amount)} + {formatINR(order.delivery_fee)}
                </Text>
              </View>
              <View style={[styles.itemRow, { marginTop: 4 }]}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Total
                </Text>
                <Text style={[styles.totalText, { color: palette.accentText }]}>
                  {formatINR(order.total_amount)}
                </Text>
              </View>
            </GlassCard>

            {deliveriesQuery.isError ? (
              <ErrorStateView
                message="Could not refresh rider delivery tracking."
                onRetry={() => void deliveriesQuery.refetch()}
              />
            ) : null}

            {billingQuery.isError ? (
              <ErrorStateView
                message="Could not load payment & refund ledger."
                onRetry={() => void billingQuery.refetch()}
              />
            ) : null}

            {billingQuery.data &&
            (billingQuery.data.payments.length > 0 ||
              billingQuery.data.refunds.length > 0) ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary, marginBottom: SPACING.sm }]}>
                  Payments & Refunds
                </Text>
                {billingQuery.data.payments.map((p) => (
                  <View key={p.id} style={styles.ledgerRow}>
                    <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                      {p.method} · {formatINR(p.amount)}
                    </Text>
                    <StatusPill label={p.status} tone={getStatusTone(p.status)} />
                  </View>
                ))}
                {billingQuery.data.refunds.map((ref) => (
                  <View key={ref.id} style={styles.ledgerRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                        Refund {formatINR(ref.amount)}
                      </Text>
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {ref.reason}
                        {ref.external_refund_ref ? ` · Ref: ${ref.external_refund_ref}` : ''}
                      </Text>
                    </View>
                    <StatusPill label={ref.status} tone={getStatusTone(ref.status)} />
                  </View>
                ))}
              </GlassCard>
            ) : null}

            {canCancel ? (
              <PrimaryButton
                title="Cancel Order"
                variant="destructive"
                size="md"
                onPress={() => setConfirmCancel(true)}
              />
            ) : null}
          </>
        )}
      </KeyboardScrollView>

      <ConfirmModal
        visible={confirmCancel}
        title="Cancel this order?"
        description="Unpacked or un-dispatched stock reservations will be released, and eligible captured payments will queue for refund."
        confirmLabel="Confirm Cancellation"
        variant="danger"
        requireTextInput
        inputLabel="Cancellation Reason"
        inputPlaceholder="e.g. Ordered incorrect strength"
        minInputLength={3}
        loading={cancelMutation.isPending}
        onCancel={() => setConfirmCancel(false)}
        onConfirm={(reason) => cancelMutation.mutate(reason)}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  wsPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADII.pill,
  },
  wsText: { ...TYPOGRAPHY.micro },
  card: { marginBottom: SPACING.md },
  pkgGroup: { marginBottom: SPACING.sm },
  itemsList: {
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  statusRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  sectionTitle: { ...TYPOGRAPHY.title },
  groupTitle: { ...TYPOGRAPHY.h2, marginBottom: SPACING.sm, marginTop: SPACING.xs },
  meta: { ...TYPOGRAPHY.caption, marginTop: 4 },
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    padding: SPACING.md,
    borderRadius: RADII.md,
  },
  bannerText: { ...TYPOGRAPHY.caption, flex: 1 },
  pkgHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm, flex: 1, minWidth: 0 },
  pkgTitle: { ...TYPOGRAPHY.bodyMedium, fontWeight: '700' },
  itemRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 6,
    gap: SPACING.sm,
  },
  itemName: { ...TYPOGRAPHY.bodyMedium, flex: 1 },
  deliverySection: {
    marginTop: SPACING.md,
    paddingTop: SPACING.md,
    borderTopWidth: 1,
  },
  driverTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  driverName: { ...TYPOGRAPHY.bodyMedium, fontWeight: '700' },
  driverActionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    marginTop: 6,
  },
  callBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  callBtnText: { ...TYPOGRAPHY.micro },
  otpBox: {
    padding: SPACING.md,
    borderRadius: RADII.md,
    borderWidth: 1,
    marginTop: SPACING.md,
  },
  otpHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  otpLabel: { ...TYPOGRAPHY.micro },
  regenBtn: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  regenText: { ...TYPOGRAPHY.micro, fontWeight: '700' },
  otpCode: {
    fontSize: 28,
    fontWeight: '800',
    letterSpacing: 6,
    marginVertical: 6,
  },
  timelineWrap: { marginTop: SPACING.md },
  timelineHeading: { ...TYPOGRAPHY.micro, marginBottom: 6 },
  timelineRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.sm,
    marginBottom: 8,
  },
  timelineDot: { width: 8, height: 8, borderRadius: 4, marginTop: 6 },
  timelineTitle: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  timelineMeta: { ...TYPOGRAPHY.micro },
  divider: { height: 1, marginVertical: SPACING.sm },
  totalText: { ...TYPOGRAPHY.h2 },
  ledgerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 8,
    gap: SPACING.sm,
  },
});
