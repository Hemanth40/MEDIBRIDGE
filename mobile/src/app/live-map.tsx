import React, { useCallback, useState } from 'react';
import {
  Linking,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Location from 'expo-location';
import { useLocalSearchParams } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  ArrowLeft,
  Crosshair,
  MapPin,
  Navigation,
  Phone,
  ShieldCheck,
  Store,
  Warehouse,
} from 'lucide-react-native';
import { deliveryApi } from '../api/deliveryApi';
import { MediBridgeMap } from '../components/maps/MediBridgeMap';
import { GlassCard } from '../components/ui/GlassCard';
import { IconButton, PrimaryButton } from '../components/ui/PrimaryButton';
import { ScreenBackground } from '../components/ui/ScreenBackground';
import { SkeletonBox } from '../components/ui/SkeletonBox';
import { ErrorStateView } from '../components/ui/StateViews';
import { StatusPill } from '../components/ui/StatusPill';
import { useToast } from '../components/ui/ToastProvider';
import { useDeliveryWebSocket } from '../hooks/useDeliveryWebSocket';
import { useAuthStore } from '../store/authStore';
import { useTheme } from '../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../theme/tokens';
import { getStatusTone, humanizeStatus } from '../utils/format';
import { useSafeBack } from '../utils/navigation';

export default function LiveMapScreen() {
  const { deliveryId, orderId } = useLocalSearchParams<{
    deliveryId: string;
    orderId?: string;
  }>();
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();
  const { height: windowHeight } = useWindowDimensions();
  const activeRole = useAuthStore((s) => s.user?.active_role);
  const safeBack = useSafeBack(
    orderId ? `/(customer)/order/${orderId}` : undefined
  );
  const [mapAreaHeight, setMapAreaHeight] = useState(
    Math.max(360, Math.round(windowHeight * 0.65))
  );

  const detailQuery = useQuery({
    queryKey: ['live-map', 'detail', deliveryId],
    queryFn: () => deliveryApi.getDeliveryDetail(deliveryId),
    enabled: Boolean(deliveryId),
    refetchInterval: 10000,
  });

  const routeQuery = useQuery({
    queryKey: ['live-map', 'route', deliveryId],
    queryFn: () => deliveryApi.getDeliveryRoute(deliveryId),
    enabled: Boolean(deliveryId),
    refetchInterval: 15000,
  });

  const handleWsEvent = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['live-map', 'detail', deliveryId] }),
      queryClient.invalidateQueries({ queryKey: ['live-map', 'route', deliveryId] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  }, [queryClient, deliveryId]);

  const deliv = detailQuery.data;
  const resolvedOrderId = orderId || deliv?.order_id;
  const wsRoom =
    activeRole === 'DELIVERY_PARTNER'
      ? deliv?.delivery_partner_id
        ? `delivery:${deliv.delivery_partner_id}`
        : null
      : activeRole === 'ADMIN_PHARMACIST'
        ? 'admin:ops'
        : resolvedOrderId
          ? `order:${resolvedOrderId}`
          : null;
  const { connected: wsConnected } = useDeliveryWebSocket(wsRoom, handleWsEvent);

  const pingGpsMutation = useMutation({
    mutationFn: async () => {
      if (!deliveryId) return null;
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        throw new Error('Location permission denied.');
      }
      const pos = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      return deliveryApi.sendLocationPing(deliveryId, {
        latitude: pos.coords.latitude.toFixed(6),
        longitude: pos.coords.longitude.toFixed(6),
      });
    },
    onSuccess: async () => {
      await handleWsEvent();
      showSuccess('GPS location updated on live map.');
    },
    onError: (err) => showError(err, 'Unable to sync GPS location.'),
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

  const distM = route?.distance_m ?? deliv?.estimated_distance_m;
  const durS = route?.duration_s ?? deliv?.estimated_duration_s;
  const distText = distM
    ? distM < 1000
      ? `${distM} m`
      : `${(distM / 1000).toFixed(1)} km`
    : '--';
  const etaText = durS ? `${Math.max(1, Math.round(durS / 60))} min` : '--';

  const handleBackPress = () => safeBack();

  return (
    <ScreenBackground withTopInset={false} withBottomInset={false}>
      <View
        style={styles.mapStage}
        onLayout={(e) => {
          const h = Math.round(e.nativeEvent.layout.height);
          if (h > 220 && Math.abs(h - mapAreaHeight) > 4) {
            setMapAreaHeight(h);
          }
        }}
      >
        {detailQuery.isLoading ? (
          <View style={styles.loadingPad}>
            <SkeletonBox height={320} />
          </View>
        ) : detailQuery.isError || !deliv ? (
          <View style={[styles.loadingPad, { paddingTop: insets.top + 32 }]}>
            <IconButton
              accessibilityLabel="Back"
              variant="glass"
              size="md"
              onPress={handleBackPress}
              icon={<ArrowLeft size={18} color={palette.textPrimary} />}
              style={{ marginBottom: SPACING.md }}
            />
            <ErrorStateView
              message="Could not load route map for this delivery."
              onRetry={() => void detailQuery.refetch()}
            />
          </View>
        ) : (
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
            distanceMeters={distM}
            durationSeconds={durS}
            routeSource={route?.route_source ?? 'estimated_fallback'}
            height={mapAreaHeight}
            interactive
          />
        )}

        {/* Floating Top Navigation Bar */}
        {deliv ? (
          <View style={[styles.floatingTopBar, { top: insets.top + 10 }]}>
            <IconButton
              accessibilityLabel="Close live map"
              variant="glass"
              size="md"
              onPress={handleBackPress}
              icon={<ArrowLeft size={18} color={palette.textPrimary} />}
            />
            <GlassCard variant="glass" padding={10} style={styles.headerPill}>
              <View style={styles.headerRow}>
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text
                    numberOfLines={1}
                    style={[TYPOGRAPHY.caption, { color: palette.textPrimary, fontWeight: '700' }]}
                  >
                    {deliv.delivery_code} · {distText} · {etaText}
                  </Text>
                  <Text
                    numberOfLines={1}
                    style={[TYPOGRAPHY.micro, { color: palette.textSecondary }]}
                  >
                    {wsConnected ? 'Live GPS Stream' : 'OpenStreetMap Navigation'}
                  </Text>
                </View>
                <StatusPill
                  label={humanizeStatus(deliv.status)}
                  tone={getStatusTone(deliv.status)}
                />
              </View>
            </GlassCard>
          </View>
        ) : null}
      </View>

      {/* Clean Docked Route Summary Sheet */}
      {deliv ? (
        <View
          style={[
            styles.bottomDock,
            {
              backgroundColor: palette.surfaceGlass,
              borderTopColor: palette.borderSubtle,
              paddingBottom: Math.max(insets.bottom, SPACING.lg),
            },
          ]}
        >
          <View style={styles.legendChips}>
            <View style={[styles.keyPill, { backgroundColor: palette.surfaceLow }]}>
              <View style={[styles.keyDot, { backgroundColor: '#00578A' }]} />
              <Text style={[styles.keyLabel, { color: palette.textSecondary }]}>
                {deliv.pickup_type === 'HUB' ? 'Central Hub' : 'Partner Pharmacy'}
              </Text>
            </View>
            <View style={[styles.keyPill, { backgroundColor: palette.surfaceLow }]}>
              <View style={[styles.keyDot, { backgroundColor: '#C24D22' }]} />
              <Text style={[styles.keyLabel, { color: palette.textSecondary }]}>
                {riderLat != null ? 'Rider Live' : 'Awaiting Rider GPS'}
              </Text>
            </View>
            <View style={[styles.keyPill, { backgroundColor: palette.surfaceLow }]}>
              <View style={[styles.keyDot, { backgroundColor: '#004341' }]} />
              <Text style={[styles.keyLabel, { color: palette.textSecondary }]}>
                Customer
              </Text>
            </View>
          </View>

          <View style={styles.routePoints}>
            <View style={styles.pointRow}>
              <View style={[styles.pointIcon, { backgroundColor: palette.statusInfoSoft }]}>
                {deliv.pickup_type === 'HUB' ? (
                  <Warehouse size={15} color={palette.statusInfo} />
                ) : (
                  <Store size={15} color={palette.statusInfo} />
                )}
              </View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={[TYPOGRAPHY.micro, { color: palette.textMuted }]}>
                  PICKUP ({deliv.pickup_type})
                </Text>
                <Text
                  numberOfLines={1}
                  style={[TYPOGRAPHY.bodyMedium, { color: palette.textPrimary, fontWeight: '600' }]}
                >
                  {deliv.pickup_name}
                </Text>
              </View>
            </View>

            <View style={styles.pointRow}>
              <View style={[styles.pointIcon, { backgroundColor: palette.accentSoft }]}>
                <MapPin size={15} color={palette.accentPrimary} />
              </View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={[TYPOGRAPHY.micro, { color: palette.textMuted }]}>
                  DROP ({humanizeStatus(deliv.handover_mode)})
                </Text>
                <Text
                  numberOfLines={1}
                  style={[TYPOGRAPHY.bodyMedium, { color: palette.textPrimary, fontWeight: '600' }]}
                >
                  {deliv.drop_label}
                </Text>
              </View>
            </View>
          </View>

          <View style={styles.dockActions}>
            {activeRole === 'DELIVERY_PARTNER' ? (
              <>
                <PrimaryButton
                  title="Sync GPS"
                  variant="secondary"
                  size="sm"
                  loading={pingGpsMutation.isPending}
                  leftIcon={<Crosshair size={15} color={palette.accentPrimary} />}
                  onPress={() => pingGpsMutation.mutate()}
                  style={{ flex: 1 }}
                />
                <PrimaryButton
                  title="Trip Controls & OTP"
                  size="sm"
                  leftIcon={<ShieldCheck size={15} color={palette.accentPrimaryText} />}
                  onPress={handleBackPress}
                  style={{ flex: 1.3 }}
                />
              </>
            ) : (
              <>
                {deliv.driver_phone ? (
                  <PrimaryButton
                    title="Call Rider"
                    variant="secondary"
                    size="sm"
                    leftIcon={<Phone size={15} color={palette.accentPrimary} />}
                    onPress={() => void Linking.openURL(`tel:${deliv.driver_phone}`)}
                    style={{ flex: 1 }}
                  />
                ) : null}
                <PrimaryButton
                  title="Order Details"
                  size="sm"
                  leftIcon={<Navigation size={15} color={palette.accentPrimaryText} />}
                  onPress={handleBackPress}
                  style={{ flex: 1 }}
                />
              </>
            )}
          </View>
        </View>
      ) : null}
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  mapStage: {
    flex: 1,
    position: 'relative',
  },
  loadingPad: {
    flex: 1,
    paddingHorizontal: SPACING.lg,
  },
  floatingTopBar: {
    position: 'absolute',
    left: SPACING.lg,
    right: SPACING.lg,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  headerPill: {
    flex: 1,
    borderRadius: 14,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  bottomDock: {
    borderTopWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.md,
    gap: SPACING.md,
  },
  legendChips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.sm,
  },
  keyPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 999,
  },
  keyDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  keyLabel: {
    ...TYPOGRAPHY.micro,
    fontWeight: '700',
  },
  routePoints: {
    gap: SPACING.sm,
  },
  pointRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
  },
  pointIcon: {
    width: 32,
    height: 32,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dockActions: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
});
