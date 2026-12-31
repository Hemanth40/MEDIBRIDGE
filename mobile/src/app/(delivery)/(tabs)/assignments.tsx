import React, { useCallback, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { AlertTriangle, Building2, MapPin, Navigation, Warehouse } from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import { useTheme } from '../../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { DeliverySummary } from '../../../types/delivery';
import { humanizeStatus } from '../../../utils/format';

export default function DeliveryAssignmentsTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [rejectingDeliv, setRejectingDeliv] = useState<DeliverySummary | null>(null);

  const dashQuery = useQuery({
    queryKey: ['delivery', 'dashboard'],
    queryFn: deliveryApi.getDashboard,
  });

  const invalidate = useCallback(async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['delivery', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'history'] }),
      queryClient.invalidateQueries({ queryKey: ['delivery', 'route'] }),
    ]);
  }, [queryClient]);

  const acceptMutation = useMutation({
    mutationFn: (assignmentId: string) => deliveryApi.acceptAssignment(assignmentId),
    onSuccess: async (del) => {
      await invalidate();
      showSuccess(`Accepted ${del.delivery_code}. Opening route map.`);
      router.replace('/(delivery)/(tabs)/home');
    },
    onError: (err) => showError(err, 'Unable to accept assignment.'),
  });

  const rejectMutation = useMutation({
    mutationFn: ({ assignmentId, reason }: { assignmentId: string; reason: string }) =>
      deliveryApi.rejectAssignment(assignmentId, reason),
    onSuccess: async () => {
      await invalidate();
      setRejectingDeliv(null);
      showSuccess('Task declined & Administrator notified.');
    },
    onError: (err) => showError(err, 'Unable to decline assignment.'),
  });

  const offered = dashQuery.data?.offered_assignments ?? [];
  const active = dashQuery.data?.active_delivery;
  const driver = dashQuery.data?.driver;

  const handleWsEvent = useCallback(() => {
    void invalidate();
  }, [invalidate]);

  useDeliveryWebSocket(
    driver?.id ? `delivery:${driver.id}` : null,
    handleWsEvent
  );

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={dashQuery.isRefetching}
        onRefresh={() => void dashQuery.refetch()}
      >
        <ScreenHeader
          title="Delivery Tasks"
          subtitle="Review direct Hub & Partner pickups before navigating"
          showBell
        />

        {driver && driver.verification_status !== 'APPROVED' ? (
          <GlassCard style={[styles.card, { borderColor: palette.statusWarning }]}>
            <View style={styles.warnRow}>
              <AlertTriangle size={18} color={palette.statusWarning} />
              <Text style={[styles.meta, { color: palette.statusWarning, flex: 1 }]}>
                Account {humanizeStatus(driver.verification_status)} — waiting for administrator approval before accepting dispatches.
              </Text>
            </View>
          </GlassCard>
        ) : null}

        {active ? (
          <GlassCard elevated style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                Active Delivery: {active.delivery_code}
              </Text>
              <StatusPill label={humanizeStatus(active.status)} tone="info" />
            </View>
            <Text style={[styles.meta, { color: palette.textSecondary }]}>
              {active.pickup_type} · {active.pickup_name} → {active.drop_label}
            </Text>
            <View
              style={[
                styles.cardFooter,
                { borderTopColor: palette.divider },
              ]}
            >
              <PrimaryButton
                title="Open Route & OTP"
                size="sm"
                onPress={() => router.push('/(delivery)/(tabs)/home')}
              />
            </View>
          </GlassCard>
        ) : null}

        {dashQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={20} width="60%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="85%" />
          </GlassCard>
        ) : dashQuery.isError ? (
          <ErrorStateView
            message="Failed to fetch delivery tasks."
            onRetry={() => void dashQuery.refetch()}
          />
        ) : offered.length === 0 ? (
          <EmptyStateView
            icon={<Navigation size={24} color={palette.accentPrimary} />}
            title="No pending offers right now"
            description="When Central Admin assigns a Hub or Partner Pharmacy package to you, accept or decline it here."
          />
        ) : (
          offered.map((del) => {
            const distKm = del.estimated_distance_m
              ? `${(del.estimated_distance_m / 1000).toFixed(1)} km`
              : '--';
            const etaMin = del.estimated_duration_s
              ? `${Math.max(1, Math.round(del.estimated_duration_s / 60))} min`
              : '--';

            return (
              <GlassCard key={del.id} elevated style={styles.card}>
                <View style={styles.rowBetween}>
                  <View style={styles.sourceRow}>
                    {del.pickup_type === 'HUB' ? (
                      <Warehouse size={17} color={palette.accentPrimary} />
                    ) : (
                      <Building2 size={17} color={palette.statusInfo} />
                    )}
                    <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                      {del.delivery_code} · {del.pickup_type}
                    </Text>
                  </View>
                  <StatusPill label={`${distKm} · ${etaMin}`} tone="info" />
                </View>

                <Text style={[styles.meta, { color: palette.textPrimary }]}>
                  Pickup: {del.pickup_name}
                </Text>
                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                  {del.pickup_address}
                </Text>
                <View style={styles.dropRow}>
                  <MapPin size={14} color={palette.accentPrimary} />
                  <Text style={[styles.meta, { color: palette.textSecondary, flex: 1 }]}>
                    {humanizeStatus(del.handover_mode)}: {del.drop_label}
                    {del.meet_landmark ? ` (${del.meet_landmark})` : ''}
                  </Text>
                </View>

                {del.active_assignment_id ? (
                  <View
                    style={[
                      styles.cardFooter,
                      { borderTopColor: palette.divider },
                    ]}
                  >
                    <PrimaryButton
                      title="Decline"
                      variant="destructive"
                      size="sm"
                      onPress={() => setRejectingDeliv(del)}
                    />
                    <PrimaryButton
                      title="Accept Task"
                      size="sm"
                      loading={acceptMutation.isPending}
                      onPress={() => acceptMutation.mutate(del.active_assignment_id!)}
                    />
                  </View>
                ) : null}
              </GlassCard>
            );
          })
        )}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(rejectingDeliv)}
        title={`Decline delivery ${rejectingDeliv?.delivery_code ?? ''}?`}
        description="Your decline reason is logged and Central Admin will dispatch another courier."
        confirmLabel="Confirm Decline"
        variant="danger"
        requireTextInput
        inputLabel="Decline Reason"
        inputPlaceholder="e.g. Too far / vehicle breakdown"
        minInputLength={3}
        loading={rejectMutation.isPending}
        onCancel={() => setRejectingDeliv(null)}
        onConfirm={(reason) => {
          if (!rejectingDeliv?.active_assignment_id) return;
          rejectMutation.mutate({
            assignmentId: rejectingDeliv.active_assignment_id,
            reason,
          });
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  card: { marginBottom: SPACING.md },
  warnRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 6,
  },
  sourceRow: { flexDirection: 'row', alignItems: 'center', gap: 6, flex: 1 },
  cardTitle: { ...TYPOGRAPHY.title },
  meta: { ...TYPOGRAPHY.caption, marginTop: 2 },
  dropRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 6,
    marginBottom: SPACING.sm,
  },
  btnRow: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.xs },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
});
