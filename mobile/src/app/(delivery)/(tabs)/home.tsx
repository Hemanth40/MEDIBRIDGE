import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BlurView } from 'expo-blur';
import * as Location from 'expo-location';
import { router } from 'expo-router';
import {
  AlertTriangle,
  Bike,
  CheckCircle2,
  Compass,
  KeyRound,
  MapPin,
  PenTool,
  Radio,
  ShieldCheck,
  X,
} from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { MediBridgeMap } from '../../../components/maps/MediBridgeMap';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { IconButton, PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SignaturePadModal } from '../../../components/ui/SignaturePad';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import {
  startDeliveryBackgroundTracking,
  stopDeliveryBackgroundTracking,
} from '../../../services/backgroundLocationTask';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, getStatusTone, humanizeStatus } from '../../../utils/format';

export default function DeliveryHomeTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [otpInput, setOtpInput] = useState('');
  const [receiverName, setReceiverName] = useState('');
  const [signatureBase64, setSignatureBase64] = useState<string | null>(null);
  const [sigModalOpen, setSigModalOpen] = useState(false);
  const [podModalOpen, setPodModalOpen] = useState(false);
  const [resumePodAfterSig, setResumePodAfterSig] = useState(false);
  const [failModalOpen, setFailModalOpen] = useState(false);
  const [gpsStatus, setGpsStatus] = useState<'idle' | 'tracking' | 'denied' | 'error'>('idle');
  const [liveCoords, setLiveCoords] = useState<{
    deliveryId: string;
    lat: number;
    lng: number;
    at: string;
  } | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const dashQuery = useQuery({
    queryKey: ['delivery', 'dashboard'],
    queryFn: deliveryApi.getDashboard,
  });

  const driver = dashQuery.data?.driver;
  const active = dashQuery.data?.active_delivery ?? null;
  const offered = dashQuery.data?.offered_assignments ?? [];
  const activeTrackingId = active?.id ?? null;
  const activePodLockedUntil = active?.pod_locked_until ?? null;

  useEffect(() => {
    if (!activeTrackingId && !activePodLockedUntil) return;
    const t = setInterval(() => {
      setNowMs(Date.now());
    }, 15000);
    return () => clearInterval(t);
  }, [activeTrackingId, activePodLockedUntil]);

  const routeQuery = useQuery({
    queryKey: ['delivery', 'route', activeTrackingId],
    queryFn: () => deliveryApi.getDeliveryRoute(activeTrackingId!),
    enabled: Boolean(activeTrackingId),
  });

  const handleWsEvent = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['delivery', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'history'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'route'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  }, [queryClient]);

  const { connected: wsConnected, sendMessage } = useDeliveryWebSocket(
    driver?.id ? `delivery:${driver.id}` : null,
    handleWsEvent
  );

  const wsConnectedRef = useRef(wsConnected);
  const sendMessageRef = useRef(sendMessage);
  useEffect(() => {
    wsConnectedRef.current = wsConnected;
    sendMessageRef.current = sendMessage;
  }, [wsConnected, sendMessage]);

  useEffect(() => {
    if (!activeTrackingId) {
      void stopDeliveryBackgroundTracking();
      return;
    }

    let cancelled = false;
    let sub: Location.LocationSubscription | null = null;

    const startWatching = async () => {
      try {
        const perm = await Location.requestForegroundPermissionsAsync();
        if (perm.status !== 'granted') {
          if (!cancelled) setGpsStatus('denied');
          return;
        }
        if (!cancelled) setGpsStatus('tracking');

        void startDeliveryBackgroundTracking(activeTrackingId);

        const pushCoords = async (coords: Location.LocationObjectCoords) => {
          if (cancelled) return;
          const nowIso = new Date().toISOString();
          setLiveCoords({
            deliveryId: activeTrackingId,
            lat: coords.latitude,
            lng: coords.longitude,
            at: nowIso,
          });
          const sentOverWs =
            wsConnectedRef.current &&
            sendMessageRef.current({
              action: 'LOCATION_PING',
              delivery_id: activeTrackingId,
              latitude: coords.latitude.toFixed(6),
              longitude: coords.longitude.toFixed(6),
              heading: coords.heading != null && coords.heading >= 0 ? coords.heading : null,
              speed_mps: coords.speed != null && coords.speed >= 0 ? coords.speed : null,
              accuracy_m: coords.accuracy != null && coords.accuracy >= 0 ? coords.accuracy : null,
            });
          if (!sentOverWs) {
            try {
              await deliveryApi.sendLocationPing(activeTrackingId, {
                latitude: coords.latitude.toFixed(6),
                longitude: coords.longitude.toFixed(6),
                heading: coords.heading != null && coords.heading >= 0 ? coords.heading : null,
                speed_mps: coords.speed != null && coords.speed >= 0 ? coords.speed : null,
                accuracy_m: coords.accuracy != null && coords.accuracy >= 0 ? coords.accuracy : null,
              });
            } catch {
              // Tolerate temporary poor connectivity without spamming UI errors.
            }
          }
        };

        try {
          const initial = await Location.getCurrentPositionAsync({
            accuracy: Location.Accuracy.Balanced,
          });
          await pushCoords(initial.coords);
        } catch {
          // Wait for watch ticks
        }

        const nextSub = await Location.watchPositionAsync(
          {
            accuracy: Location.Accuracy.Balanced,
            timeInterval: 8000,
            distanceInterval: 15,
          },
          (loc) => {
            void pushCoords(loc.coords);
          }
        );
        if (cancelled) {
          nextSub.remove();
          return;
        }
        sub = nextSub;
      } catch {
        if (!cancelled) setGpsStatus('error');
      }
    };

    void startWatching();

    return () => {
      cancelled = true;
      sub?.remove();
      void stopDeliveryBackgroundTracking();
    };
  }, [activeTrackingId]);

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['delivery', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'history'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'route'] }),
    ]);
  };

  const availMutation = useMutation({
    mutationFn: (next: 'ONLINE' | 'OFFLINE') => deliveryApi.updateAvailability(next),
    onSuccess: async (updated) => {
      await invalidateAll();
      showSuccess(`Availability updated to ${updated.availability_status}.`);
    },
    onError: (err) => showError(err, 'Unable to update availability.'),
  });

  const stepMutation = useMutation({
    mutationFn: async (
      action: 'ARRIVE_PICKUP' | 'CONFIRM_PICKUP' | 'START_TRANSIT' | 'ARRIVE_CUSTOMER'
    ) => {
      if (!active) throw new Error('No active delivery.');
      if (action === 'ARRIVE_PICKUP') return deliveryApi.arrivedPickup(active.id);
      if (action === 'CONFIRM_PICKUP') return deliveryApi.confirmPickup(active.id);
      if (action === 'START_TRANSIT') return deliveryApi.startTransit(active.id);
      return deliveryApi.arrivedCustomer(active.id);
    },
    onSuccess: async (updated) => {
      await invalidateAll();
      if (
        updated.status === 'ARRIVED_AT_CUSTOMER' ||
        updated.status === 'AWAITING_POD'
      ) {
        setPodModalOpen(true);
        showSuccess('Arrived at customer. Ask customer for their 6-digit OTP to complete delivery.');
        return;
      }
      showSuccess(`Delivery ${updated.delivery_code} → ${humanizeStatus(updated.status)}.`);
    },
    onError: (err) => showError(err, 'Unable to advance delivery step.'),
  });

  const pingNowMutation = useMutation({
    mutationFn: async () => {
      if (!active) return null;
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        setGpsStatus('denied');
        throw new Error('Location permission denied on device.');
      }
      const pos = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      const res = await deliveryApi.sendLocationPing(active.id, {
        latitude: pos.coords.latitude.toFixed(6),
        longitude: pos.coords.longitude.toFixed(6),
      });
      setLiveCoords({
        deliveryId: active.id,
        lat: pos.coords.latitude,
        lng: pos.coords.longitude,
        at: res.last_location_at,
      });
      return res;
    },
    onSuccess: () => {
      setGpsStatus('tracking');
      showSuccess('Live GPS synced.');
    },
    onError: (err) => showError(err, 'GPS update failed.'),
  });

  const verifyPodMutation = useMutation({
    mutationFn: () =>
      deliveryApi.verifyPod(active!.id, {
        otp: otpInput.trim(),
        receiver_name: receiverName.trim() || undefined,
        signature_base64: signatureBase64 ?? undefined,
      }),
    onSuccess: async (done) => {
      await invalidateAll();
      setPodModalOpen(false);
      setOtpInput('');
      setReceiverName('');
      setSignatureBase64(null);
      showSuccess(`Verified POD & completed ${done.delivery_code}!`);
    },
    onError: (err) => {
      void invalidateAll();
      showError(err, 'OTP verification failed.');
    },
  });

  const failMutation = useMutation({
    mutationFn: (reason: string) =>
      deliveryApi.failDelivery(active!.id, { reason, return_to_source: true }),
    onSuccess: async (res) => {
      await invalidateAll();
      setFailModalOpen(false);
      showSuccess(`Delivery ${res.delivery_code} marked failed & admin notified.`);
    },
    onError: (err) => showError(err, 'Could not mark delivery failed.'),
  });

  const onlineToggle = driver ? (
    <Pressable
      disabled={driver.verification_status !== 'APPROVED' || availMutation.isPending}
      onPress={() =>
        availMutation.mutate(
          driver.availability_status === 'ONLINE' ? 'OFFLINE' : 'ONLINE'
        )
      }
      style={[
        styles.availChip,
        {
          backgroundColor:
            driver.availability_status === 'ONLINE'
              ? palette.statusSuccessSoft
              : palette.surfaceGlass,
          borderColor:
            driver.availability_status === 'ONLINE'
              ? palette.accentPrimary
              : palette.borderSubtle,
          opacity: driver.verification_status !== 'APPROVED' ? 0.5 : 1,
        },
      ]}
    >
      <Radio
        size={14}
        color={
          driver.availability_status === 'ONLINE'
            ? palette.accentPrimary
            : palette.textMuted
        }
      />
      <Text
        style={{
          ...TYPOGRAPHY.caption,
          fontWeight: '700',
          color:
            driver.availability_status === 'ONLINE'
              ? palette.accentText
              : palette.textSecondary,
        }}
      >
        {driver.availability_status}
      </Text>
    </Pressable>
  ) : undefined;

  const effectiveGpsStatus = activeTrackingId ? gpsStatus : 'idle';
  const activeLiveCoords =
    liveCoords && liveCoords.deliveryId === activeTrackingId ? liveCoords : null;
  const displayedRiderLat =
    activeLiveCoords?.lat ??
    (active?.last_known_latitude ? Number(active.last_known_latitude) : null);
  const displayedRiderLng =
    activeLiveCoords?.lng ??
    (active?.last_known_longitude ? Number(active.last_known_longitude) : null);
  const displayedLastAt = activeLiveCoords?.at ?? active?.last_location_at;
  const computedStale = displayedLastAt
    ? nowMs - new Date(displayedLastAt).getTime() > 120_000
    : Boolean(active?.location_stale);

  const canFailActive = Boolean(
    active &&
      ['PICKED_UP', 'IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD'].includes(
        active.status
      )
  );
  const isPodLocked = Boolean(
    active?.pod_locked_until && new Date(active.pod_locked_until).getTime() > nowMs
  );

  return (
    <ScreenBackground withBottomInset={false}>
      <View style={styles.headerArea}>
        <ScreenHeader
          eyebrow="IN-APP DELIVERY NAVIGATION"
          title={active ? active.delivery_code : 'Dispatch & Route Map'}
          showBell
          rightSlot={onlineToggle}
        />
      </View>

      {dashQuery.isLoading ? (
        <View style={styles.pad}>
          <GlassCard>
            <SkeletonBox height={220} style={{ marginBottom: 12 }} />
            <SkeletonBox height={18} width="60%" />
          </GlassCard>
        </View>
      ) : dashQuery.isError || !driver ? (
        <View style={styles.pad}>
          <ErrorStateView
            message="Failed to load delivery dashboard."
            onRetry={() => void dashQuery.refetch()}
          />
        </View>
      ) : active ? (
        <View style={styles.mapFirstRoot}>
          <View style={styles.pinnedMapWrap}>
            <MediBridgeMap
              pickupLat={Number(active.pickup_latitude)}
              pickupLng={Number(active.pickup_longitude)}
              pickupLabel={active.pickup_name}
              pickupType={active.pickup_type}
              dropLat={Number(active.drop_latitude)}
              dropLng={Number(active.drop_longitude)}
              dropLabel={active.drop_label}
              riderLat={displayedRiderLat}
              riderLng={displayedRiderLng}
              lastLocationAt={displayedLastAt}
              locationStale={computedStale}
              geometryCoordinates={routeQuery.data?.geometry_coordinates}
              distanceMeters={routeQuery.data?.distance_m ?? active.estimated_distance_m}
              durationSeconds={
                routeQuery.data?.duration_s ?? active.estimated_duration_s
              }
              routeSource={routeQuery.data?.route_source ?? 'estimated_fallback'}
              deliveryId={active.id}
              compact
              height={152}
            />
          </View>

          <KeyboardScrollView
            style={{ flex: 1 }}
            contentContainerStyle={styles.sheetPad}
            refreshing={dashQuery.isRefetching}
            onRefresh={() => void invalidateAll()}
          >
            {offered.length > 0 ? (
              <GlassCard
                elevated
                padding={SPACING.md}
                style={[styles.card, { borderColor: palette.accentPrimary }]}
              >
                <View style={styles.rowBetween}>
                  <Text
                    numberOfLines={1}
                    style={[styles.cardTitle, { color: palette.textPrimary, flex: 1, minWidth: 0 }]}
                  >
                    {offered.length} Queued Offer(s)
                  </Text>
                  <PrimaryButton
                    title="View Tasks"
                    size="sm"
                    onPress={() => router.push('/(delivery)/(tabs)/assignments')}
                  />
                </View>
              </GlassCard>
            ) : null}

            {effectiveGpsStatus === 'denied' || effectiveGpsStatus === 'error' ? (
              <GlassCard style={[styles.card, { borderColor: palette.statusWarning }]}>
                <View style={styles.rowLeft}>
                  <AlertTriangle size={16} color={palette.statusWarning} />
                  <Text style={[styles.meta, { color: palette.statusWarning, flex: 1 }]}>
                    GPS disabled or unavailable. Showing last known location.
                  </Text>
                </View>
              </GlassCard>
            ) : null}

            <GlassCard style={styles.card}>
              <View style={styles.rowBetween}>
                <Text
                  numberOfLines={1}
                  style={[styles.cardTitle, { color: palette.textPrimary, flex: 1, minWidth: 0 }]}
                >
                  #{active.order_number} · {active.package_code}
                </Text>
                <StatusPill
                  label={humanizeStatus(active.status)}
                  tone={getStatusTone(active.status)}
                />
              </View>

              <Text style={[styles.meta, { color: palette.textSecondary }]} numberOfLines={2}>
                Pickup ({active.pickup_type}): {active.pickup_name}
              </Text>

              <View
                style={[
                  styles.dropBanner,
                  {
                    backgroundColor: palette.surfaceLow,
                    borderColor: palette.borderSubtle,
                  },
                ]}
              >
                <MapPin size={15} color={palette.accentPrimary} />
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text
                    style={{
                      ...TYPOGRAPHY.caption,
                      fontWeight: '700',
                      color: palette.textPrimary,
                    }}
                  >
                    {active.handover_mode === 'MEET_AT_LOCATION'
                      ? 'Meet-at-Location Pin'
                      : 'Doorstep Delivery'}
                  </Text>
                  <Text style={[styles.meta, { color: palette.textSecondary }]} numberOfLines={2}>
                    {active.drop_label}
                    {active.meet_landmark ? ` · ${active.meet_landmark}` : ''}
                  </Text>
                </View>
              </View>

              <View style={styles.metaBar}>
                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  WS: {wsConnected ? 'Live' : 'Poll'} · GPS:{' '}
                  {effectiveGpsStatus === 'tracking' ? 'Streaming' : effectiveGpsStatus}
                </Text>
                <Pressable onPress={() => pingNowMutation.mutate()}>
                  <Text
                    style={{
                      ...TYPOGRAPHY.caption,
                      fontWeight: '700',
                      color: palette.accentPrimary,
                    }}
                  >
                    Sync GPS
                  </Text>
                </Pressable>
              </View>

              {active.status === 'ACCEPTED' ? (
                <PrimaryButton
                  title={`Arrived at ${
                    active.pickup_type === 'HUB' ? 'Central Hub' : 'Partner Pharmacy'
                  }`}
                  size="lg"
                  loading={stepMutation.isPending}
                  onPress={() => stepMutation.mutate('ARRIVE_PICKUP')}
                />
              ) : active.status === 'ARRIVED_AT_PICKUP' ? (
                <PrimaryButton
                  title="Verify Package & Confirm Pickup"
                  size="lg"
                  loading={stepMutation.isPending}
                  onPress={() => stepMutation.mutate('CONFIRM_PICKUP')}
                />
              ) : active.status === 'PICKED_UP' ? (
                <PrimaryButton
                  title="Start Delivery Navigation"
                  size="lg"
                  loading={stepMutation.isPending}
                  onPress={() => stepMutation.mutate('START_TRANSIT')}
                />
              ) : active.status === 'IN_TRANSIT' ? (
                <PrimaryButton
                  title="Arrived at Customer Location"
                  size="lg"
                  loading={stepMutation.isPending}
                  onPress={() => stepMutation.mutate('ARRIVE_CUSTOMER')}
                />
              ) : active.status === 'ARRIVED_AT_CUSTOMER' ||
                active.status === 'AWAITING_POD' ? (
                <View style={{ gap: SPACING.sm }}>
                  <View
                    style={[
                      styles.podRequiredBanner,
                      {
                        backgroundColor: palette.statusWarningSoft,
                        borderColor: palette.statusWarning,
                      },
                    ]}
                  >
                    <KeyRound size={15} color={palette.statusWarning} />
                    <Text
                      style={{
                        ...TYPOGRAPHY.caption,
                        fontWeight: '700',
                        color: palette.statusWarning,
                        flex: 1,
                      }}
                    >
                      Customer OTP verification is mandatory to complete this order.
                    </Text>
                  </View>
                  <PrimaryButton
                    title="Verify Customer OTP & Complete"
                    size="lg"
                    leftIcon={<ShieldCheck size={17} color={palette.accentPrimaryText} />}
                    onPress={() => setPodModalOpen(true)}
                  />
                </View>
              ) : null}

              {/* Clean 4-Step Delivery Progress Indicator */}
              <View style={styles.stepBarRow}>
                {[
                  {
                    label: 'Pickup',
                    done: ['ARRIVED_AT_PICKUP', 'PICKED_UP', 'IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD', 'DELIVERED'].includes(active.status),
                  },
                  {
                    label: 'Picked Up',
                    done: ['PICKED_UP', 'IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD', 'DELIVERED'].includes(active.status),
                  },
                  {
                    label: 'At Drop',
                    done: ['ARRIVED_AT_CUSTOMER', 'AWAITING_POD', 'DELIVERED'].includes(active.status),
                  },
                  {
                    label: 'OTP POD',
                    done: active.status === 'DELIVERED',
                  },
                ].map((st) => (
                  <View key={st.label} style={styles.stepCol}>
                    <View
                      style={[
                        styles.stepTrack,
                        {
                          backgroundColor: st.done
                            ? palette.accentPrimary
                            : palette.surfaceLow,
                        },
                      ]}
                    />
                    <Text
                      numberOfLines={1}
                      style={[
                        styles.stepLabel,
                        {
                          color: st.done
                            ? palette.accentPrimary
                            : palette.textMuted,
                        },
                      ]}
                    >
                      {st.label}
                    </Text>
                  </View>
                ))}
              </View>
            </GlassCard>

            {active.status === 'ARRIVED_AT_CUSTOMER' ||
            active.status === 'AWAITING_POD' ? (
              <GlassCard elevated style={styles.card}>
                <View style={styles.rowBetween}>
                  <View style={[styles.rowLeft, { flex: 1, minWidth: 0, marginTop: 0 }]}>
                    <ShieldCheck size={18} color={palette.accentPrimary} />
                    <Text
                      numberOfLines={1}
                      style={[styles.cardTitle, { color: palette.textPrimary }]}
                    >
                      OTP Proof of Delivery
                    </Text>
                  </View>
                  <StatusPill label="MANDATORY" tone="warning" />
                </View>
                <Text
                  style={[
                    styles.meta,
                    { color: palette.textSecondary, marginTop: 4, marginBottom: SPACING.sm },
                  ]}
                >
                  Ask the customer for the 6-digit OTP displayed in their Order screen (Attempts:{' '}
                  {active.pod_attempts_used}/{active.pod_max_attempts}).
                </Text>
                <PrimaryButton
                  title="Open Customer OTP Entry"
                  size="md"
                  leftIcon={<KeyRound size={16} color={palette.accentPrimaryText} />}
                  onPress={() => setPodModalOpen(true)}
                />
              </GlassCard>
            ) : null}

            {canFailActive ? (
              <PrimaryButton
                title="Report Failed Delivery / Customer Unavailable"
                variant="destructive"
                size="md"
                onPress={() => setFailModalOpen(true)}
                style={{ marginBottom: SPACING.md }}
              />
            ) : null}

            {active.events.length > 0 ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionSub, { color: palette.textSecondary }]}>
                  MILESTONE EVENTS
                </Text>
                {active.events.map((evt) => (
                  <View key={evt.id} style={styles.eventRow}>
                    <View
                      style={[
                        styles.eventDot,
                        { backgroundColor: palette.accentPrimary },
                      ]}
                    />
                    <View style={{ flex: 1 }}>
                      <Text style={[styles.eventTitle, { color: palette.textPrimary }]}>
                        {humanizeStatus(evt.event_type)}
                      </Text>
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {formatDateTime(evt.created_at)}
                      </Text>
                    </View>
                  </View>
                ))}
              </GlassCard>
            ) : null}
          </KeyboardScrollView>
        </View>
      ) : (
        <KeyboardScrollView
          contentContainerStyle={styles.pad}
          refreshing={dashQuery.isRefetching}
          onRefresh={() => void invalidateAll()}
        >
          {driver.verification_status !== 'APPROVED' ? (
            <GlassCard
              elevated
              style={[styles.card, { borderColor: palette.statusWarning }]}
            >
              <View style={styles.rowLeft}>
                <AlertTriangle size={20} color={palette.statusWarning} />
                <Text style={[styles.cardTitle, { color: palette.statusWarning }]}>
                  Account Verification {humanizeStatus(driver.verification_status)}
                </Text>
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary, marginTop: 6 }]}>
                Central Admin must verify your vehicle RC ({driver.vehicle_registration}) and Driving License (
                {driver.driving_license_number}) before you can go ONLINE or accept deliveries.
              </Text>
            </GlassCard>
          ) : null}

          {offered.length > 0 ? (
            <GlassCard
              elevated
              style={[styles.card, { borderColor: palette.accentPrimary }]}
            >
              <View style={styles.rowBetween}>
                <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                  {offered.length} New Assignment Offer(s)
                </Text>
                <StatusPill label="ACTION NEEDED" tone="warning" />
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {offered[0].pickup_type} ({offered[0].pickup_name}) → {offered[0].drop_label}
              </Text>
              <View
                style={{
                  flexDirection: 'row',
                  justifyContent: 'flex-end',
                  marginTop: SPACING.sm,
                  paddingTop: SPACING.sm,
                  borderTopWidth: StyleSheet.hairlineWidth,
                  borderTopColor: palette.divider,
                }}
              >
                <PrimaryButton
                  title="Review in Tasks"
                  size="sm"
                  onPress={() => router.push('/(delivery)/(tabs)/assignments')}
                />
              </View>
            </GlassCard>
          ) : null}

          <GlassCard elevated style={styles.mapIdle}>
            <View style={[styles.mapBadge, { backgroundColor: palette.accentSoft }]}>
              <Compass size={26} color={palette.accentPrimary} />
            </View>
            <Text style={[styles.mapTitle, { color: palette.textPrimary }]}>
              OpenStreetMap + OSRM Ready
            </Text>
            <Text style={[styles.mapDesc, { color: palette.textSecondary }]}>
              Accept an assignment from Tasks to begin live navigation, direct Hub or Partner pickups, and 6-digit OTP proof of delivery.
            </Text>
          </GlassCard>

          <GlassCard style={styles.card}>
            <View style={styles.rowBetween}>
              <View style={styles.rowLeft}>
                <Bike size={20} color={palette.accentPrimary} />
                <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                  {driver.vehicle_type} · {driver.vehicle_registration}
                </Text>
              </View>
              <StatusPill
                label={humanizeStatus(driver.verification_status)}
                tone={getStatusTone(driver.verification_status)}
              />
            </View>
            <Text style={[styles.meta, { color: palette.textSecondary }]}>
              License: {driver.driving_license_number} · Completed Trips:{' '}
              {dashQuery.data?.completed_count ?? 0}
            </Text>
            {driver.verification_status === 'APPROVED' &&
            driver.availability_status === 'OFFLINE' ? (
              <PrimaryButton
                title="Go ONLINE to Receive Tasks"
                size="md"
                style={{ marginTop: SPACING.sm }}
                loading={availMutation.isPending}
                onPress={() => availMutation.mutate('ONLINE')}
              />
            ) : driver.verification_status === 'APPROVED' ? (
              <View style={styles.rowLeft}>
                <CheckCircle2 size={15} color={palette.accentPrimary} />
                <Text style={[styles.meta, { color: palette.accentText }]}>
                  ONLINE · Waiting for dispatch assignment
                </Text>
              </View>
            ) : null}
          </GlassCard>
        </KeyboardScrollView>
      )}

      <Modal
        visible={podModalOpen && Boolean(active)}
        transparent
        animationType="fade"
        onRequestClose={() => {
          if (!verifyPodMutation.isPending) setPodModalOpen(false);
        }}
      >
        <View style={styles.podBackdrop}>
          <BlurView intensity={26} tint="dark" style={StyleSheet.absoluteFill} />
          <View style={[StyleSheet.absoluteFill, styles.podScrim]} />

          <GlassCard variant="elevated" padding={SPACING.xl} style={styles.podSheet}>
            <View style={styles.rowBetween}>
              <View style={[styles.rowLeft, { flex: 1, minWidth: 0, marginTop: 0 }]}>
                <ShieldCheck size={20} color={palette.accentPrimary} />
                <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                  Proof of Delivery
                </Text>
              </View>
              <IconButton
                accessibilityLabel="Close OTP modal"
                variant="glass"
                size="sm"
                disabled={verifyPodMutation.isPending}
                onPress={() => setPodModalOpen(false)}
                icon={<X size={16} color={palette.textPrimary} />}
              />
            </View>

            <Text style={[styles.meta, { color: palette.textSecondary, marginBottom: SPACING.md }]}>
              Enter the mandatory 6-digit OTP shown on the customer’s Order screen. Attempts:{' '}
              {active?.pod_attempts_used ?? 0}/{active?.pod_max_attempts ?? 5}
              {active?.pod_expires_at ? ` · Expires ${formatDateTime(active.pod_expires_at)}` : ''}
            </Text>

            {isPodLocked ? (
              <View style={[styles.lockBox, { backgroundColor: palette.statusDangerSoft }]}>
                <Text style={{ ...TYPOGRAPHY.caption, color: palette.statusDanger }}>
                  Too many failed OTP attempts. Verification is locked until{' '}
                  {formatDateTime(active?.pod_locked_until)}. Wait for cooldown before retrying.
                </Text>
              </View>
            ) : null}

            <FormInput
              label="Customer 6-Digit OTP (Mandatory)"
              placeholder="• • • • • •"
              keyboardType="number-pad"
              maxLength={6}
              autoFocus
              value={otpInput}
              onChangeText={(txt) => setOtpInput(txt.replace(/[^0-9]/g, ''))}
              style={styles.otpModalInput}
            />

            <FormInput
              label="Receiver Name (Optional)"
              placeholder="Recipient full name"
              value={receiverName}
              onChangeText={setReceiverName}
            />

            <Pressable
              onPress={() => {
                setPodModalOpen(false);
                setResumePodAfterSig(true);
                setSigModalOpen(true);
              }}
              style={[
                styles.sigBtn,
                {
                  backgroundColor: signatureBase64
                    ? palette.statusSuccessSoft
                    : palette.surfaceLow,
                  borderColor: signatureBase64
                    ? palette.statusSuccess
                    : palette.borderSubtle,
                },
              ]}
            >
              <PenTool
                size={16}
                color={
                  signatureBase64 ? palette.statusSuccess : palette.textSecondary
                }
              />
              <Text
                style={{
                  ...TYPOGRAPHY.caption,
                  fontWeight: '600',
                  color: signatureBase64
                    ? palette.statusSuccess
                    : palette.textPrimary,
                }}
              >
                {signatureBase64
                  ? 'Receiver Signature Attached (Tap to Redraw)'
                  : 'Add Receiver Signature (Optional)'}
              </Text>
            </Pressable>

            <PrimaryButton
              title="Verify OTP & Complete Delivery"
              size="lg"
              loading={verifyPodMutation.isPending}
              disabled={isPodLocked || otpInput.trim().length !== 6}
              onPress={() => verifyPodMutation.mutate()}
            />
          </GlassCard>
        </View>
      </Modal>

      <SignaturePadModal
        visible={sigModalOpen}
        onCancel={() => {
          setSigModalOpen(false);
          if (resumePodAfterSig) {
            setResumePodAfterSig(false);
            setPodModalOpen(true);
          }
        }}
        onSave={(b64) => {
          setSignatureBase64(b64);
          setSigModalOpen(false);
          if (resumePodAfterSig) {
            setResumePodAfterSig(false);
            setPodModalOpen(true);
          }
          showSuccess('Signature attached for OTP verification.');
        }}
      />

      <ConfirmModal
        visible={failModalOpen}
        title={`Report failed delivery (${active?.delivery_code ?? ''})?`}
        description="The package will be marked FAILED / RETURNED and Central Admin will be alerted immediately."
        confirmLabel="Submit Failure"
        variant="danger"
        requireTextInput
        inputLabel="Failure Reason"
        inputPlaceholder="e.g. Customer unreachable after 3 calls / wrong address"
        minInputLength={3}
        loading={failMutation.isPending}
        onCancel={() => setFailModalOpen(false)}
        onConfirm={(reason) => failMutation.mutate(reason)}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  headerArea: { paddingHorizontal: SPACING.lg },
  pad: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  mapFirstRoot: { flex: 1 },
  pinnedMapWrap: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.sm,
  },
  sheetPad: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.xs,
    paddingBottom: SPACING.xxxl,
  },
  availChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  card: { marginBottom: SPACING.md },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  rowLeft: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 },
  cardTitle: { ...TYPOGRAPHY.title },
  meta: { ...TYPOGRAPHY.caption, marginTop: 2 },
  dropBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    padding: SPACING.sm,
    borderWidth: 1,
    borderRadius: RADII.md,
    marginTop: SPACING.sm,
  },
  metaBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  lockBox: {
    padding: SPACING.sm,
    borderRadius: RADII.sm,
    marginBottom: SPACING.sm,
  },
  podRequiredBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: SPACING.sm + 2,
    borderRadius: RADII.control,
    borderWidth: 1,
  },
  podBackdrop: {
    flex: 1,
    justifyContent: 'center',
    padding: SPACING.xl,
  },
  podScrim: {
    backgroundColor: 'rgba(6, 12, 10, 0.58)',
  },
  podSheet: {
    width: '100%',
    borderRadius: RADII.xl,
  },
  otpModalInput: {
    fontSize: 22,
    fontWeight: '700',
    letterSpacing: 6,
    textAlign: 'center',
  },
  sigBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 12,
    borderRadius: RADII.md,
    borderWidth: 1,
    marginBottom: SPACING.md,
  },
  sectionSub: { ...TYPOGRAPHY.micro, marginBottom: SPACING.sm },
  eventRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.sm,
    marginBottom: 8,
  },
  eventDot: { width: 8, height: 8, borderRadius: 4, marginTop: 6 },
  eventTitle: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  stepBarRow: {
    flexDirection: 'row',
    gap: SPACING.xs + 2,
    marginTop: SPACING.md,
  },
  stepCol: {
    flex: 1,
    gap: 5,
  },
  stepTrack: {
    height: 6,
    borderRadius: 3,
  },
  stepLabel: {
    fontSize: 10,
    fontWeight: '600',
    textAlign: 'center',
  },
  mapIdle: {
    marginBottom: SPACING.md,
    alignItems: 'center',
    paddingVertical: SPACING.xl,
  },
  mapBadge: {
    width: 54,
    height: 54,
    borderRadius: 27,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.md,
  },
  mapTitle: { ...TYPOGRAPHY.h2, textAlign: 'center', marginBottom: 6 },
  mapDesc: { ...TYPOGRAPHY.body, textAlign: 'center' },
});
