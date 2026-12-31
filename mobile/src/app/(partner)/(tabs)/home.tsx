import React, { useCallback } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { Inbox, Wifi, WifiOff } from 'lucide-react-native';
import { partnerApi } from '../../../api/partnerApi';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SegmentedControl } from '../../../components/ui/SegmentedControl';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, getStatusTone, humanizeStatus } from '../../../utils/format';

export default function PartnerHomeTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const dashQuery = useQuery({
    queryKey: ['partner', 'dashboard'],
    queryFn: partnerApi.getDashboard,
  });

  const reqQuery = useQuery({
    queryKey: ['partner', 'requests', 'SENT_TO_PARTNER'],
    queryFn: () => partnerApi.listRequests('SENT_TO_PARTNER'),
  });

  const dash = dashQuery.data;

  const handleWsEvent = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['partner', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'requests'] }),
    ]);
  }, [queryClient]);

  const { connected: wsConnected } = useDeliveryWebSocket(
    dash?.partner_id ? `partner:${dash.partner_id}` : null,
    handleWsEvent
  );

  const statusMutation = useMutation({
    mutationFn: (mode: 'OPEN' | 'BUSY' | 'CLOSED') =>
      partnerApi.updateOperatingStatus(mode),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ['partner'] });
      showSuccess(`Store status updated to ${updated.operating_status}.`);
    },
    onError: (err) => showError(err, 'Unable to change operating status.'),
  });

  const handleRefresh = () => {
    void Promise.all([dashQuery.refetch(), reqQuery.refetch()]);
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={dashQuery.isRefetching || reqQuery.isRefetching}
        onRefresh={handleRefresh}
      >
        <ScreenHeader
          eyebrow="Partner Pharmacy Portal"
          title={dash?.pharmacy_name ?? 'Store Portal'}
          subtitle="Direct sourcing queue & live store availability"
          showBell
          showThemeToggle
          rightSlot={
            dash?.partner_id ? (
              <View
                style={[
                  styles.wsPill,
                  {
                    backgroundColor: wsConnected
                      ? palette.statusSuccessSoft
                      : palette.surfaceLow,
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
                    { color: wsConnected ? palette.statusSuccess : palette.textMuted },
                  ]}
                >
                  {wsConnected ? 'Live' : 'Sync'}
                </Text>
              </View>
            ) : undefined
          }
        />

        {dashQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={20} width="55%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={14} width="80%" />
          </GlassCard>
        ) : dashQuery.isError || !dash ? (
          <ErrorStateView
            message="Could not fetch partner dashboard."
            onRetry={() => void dashQuery.refetch()}
          />
        ) : (
          <>
            {/* Verification + Operating Mode Toggle */}
            <GlassCard style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.sectionLabel, { color: palette.textSecondary }]}>
                  License & Store Mode
                </Text>
                <StatusPill
                  label={humanizeStatus(dash.verification_status)}
                  tone={getStatusTone(dash.verification_status)}
                />
              </View>

              {dash.verification_status === 'APPROVED' ? (
                <SegmentedControl
                  value={dash.operating_status as 'OPEN' | 'BUSY' | 'CLOSED'}
                  onChange={(next) => {
                    if (!statusMutation.isPending && next !== dash.operating_status) {
                      statusMutation.mutate(next);
                    }
                  }}
                  options={[
                    { key: 'OPEN', label: 'OPEN' },
                    { key: 'BUSY', label: 'BUSY' },
                    { key: 'CLOSED', label: 'CLOSED' },
                  ]}
                />
              ) : (
                <Text style={[styles.meta, { color: palette.statusWarning }]}>
                  Awaiting Central Administrator license verification before receiving sourcing requests.
                </Text>
              )}
            </GlassCard>

            {/* Clean 4-Column Borderless Metric Strip */}
            <GlassCard padding={0} style={styles.card}>
              <View style={styles.kpiGrid}>
                <Pressable
                  style={[styles.kpiCell, { borderRightColor: palette.divider }]}
                  onPress={() => router.push('/(partner)/(tabs)/requests')}
                >
                  <Text style={[styles.kpiVal, { color: palette.secondary }]}>
                    {dash.incoming_requests}
                  </Text>
                  <Text style={[styles.kpiLbl, { color: palette.textMuted }]}>
                    Incoming
                  </Text>
                </Pressable>
                <Pressable
                  style={[styles.kpiCell, { borderRightColor: palette.divider }]}
                  onPress={() => router.push('/(partner)/(tabs)/requests')}
                >
                  <Text style={[styles.kpiVal, { color: palette.accentPrimary }]}>
                    {dash.accepted_requests}
                  </Text>
                  <Text style={[styles.kpiLbl, { color: palette.textMuted }]}>
                    Accepted
                  </Text>
                </Pressable>
                <Pressable
                  style={[styles.kpiCell, { borderRightColor: palette.divider }]}
                  onPress={() => router.push('/(partner)/(tabs)/requests')}
                >
                  <Text style={[styles.kpiVal, { color: palette.tertiary }]}>
                    {dash.pending_preparation}
                  </Text>
                  <Text style={[styles.kpiLbl, { color: palette.textMuted }]}>
                    Preparing
                  </Text>
                </Pressable>
                <Pressable
                  style={[styles.kpiCell, { borderRightWidth: 0 }]}
                  onPress={() => router.push('/(partner)/(tabs)/inventory')}
                >
                  <Text style={[styles.kpiVal, { color: palette.statusSuccess }]}>
                    {dash.total_available_units}
                  </Text>
                  <Text style={[styles.kpiLbl, { color: palette.textMuted }]}>
                    Units
                  </Text>
                </Pressable>
              </View>
            </GlassCard>

            <View style={styles.sectionHeader}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Incoming Requests ({reqQuery.data?.length ?? 0})
              </Text>
              <Pressable onPress={() => router.push('/(partner)/(tabs)/requests')}>
                <Text style={[styles.linkText, { color: palette.accentPrimary }]}>
                  View all
                </Text>
              </Pressable>
            </View>

            {(reqQuery.data?.length ?? 0) === 0 ? (
              <EmptyStateView
                icon={<Inbox size={24} color={palette.accentPrimary} />}
                title="No pending requests"
                description="When the Central Hub sources medicines from your store, requests appear cleanly here."
              />
            ) : (
              reqQuery.data?.slice(0, 3).map((req) => (
                <GlassCard key={req.id} style={styles.card}>
                  <View style={styles.rowBetween}>
                    <View>
                      <Text style={[styles.reqCode, { color: palette.textMuted }]}>
                        {req.request_code}
                      </Text>
                      <Text style={[styles.cardHeading, { color: palette.textPrimary }]}>
                        Sourcing Dispatch Request
                      </Text>
                    </View>
                    <StatusPill label={humanizeStatus(req.status)} tone="warning" />
                  </View>

                  <Text style={[styles.expiry, { color: palette.textMuted }]}>
                    Respond by {formatDateTime(req.expires_at)}
                  </Text>

                  <View
                    style={[styles.lineList, { borderTopColor: palette.divider }]}
                  >
                    {req.items.map((item) => (
                      <View key={item.id} style={styles.lineItem}>
                        <Text style={[styles.meta, { color: palette.textPrimary, flex: 1 }]}>
                          {item.medicine_name} ({item.strength})
                        </Text>
                        <Text style={[styles.qtyBold, { color: palette.accentPrimary }]}>
                          ×{item.requested_qty}
                        </Text>
                      </View>
                    ))}
                  </View>

                  <View
                    style={{
                      flexDirection: 'row',
                      justifyContent: 'flex-end',
                      marginTop: SPACING.md,
                      paddingTop: SPACING.sm,
                      borderTopWidth: StyleSheet.hairlineWidth,
                      borderTopColor: palette.divider,
                    }}
                  >
                    <PrimaryButton
                      title="Review & Reserve Stock"
                      size="sm"
                      onPress={() => router.push('/(partner)/(tabs)/requests')}
                    />
                  </View>
                </GlassCard>
              ))
            )}
          </>
        )}
      </KeyboardScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  wsPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: RADII.pill,
  },
  wsText: {
    ...TYPOGRAPHY.micro,
  },
  card: {
    marginBottom: SPACING.md,
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  sectionLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  kpiGrid: {
    flexDirection: 'row',
    paddingVertical: SPACING.md + 2,
  },
  kpiCell: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    borderRightWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: 4,
    gap: 2,
  },
  kpiVal: {
    ...TYPOGRAPHY.h1,
    fontSize: 19,
  },
  kpiLbl: {
    ...TYPOGRAPHY.micro,
    fontWeight: '500',
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  sectionTitle: {
    ...TYPOGRAPHY.h2,
  },
  linkText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  reqCode: {
    ...TYPOGRAPHY.micro,
    marginBottom: 2,
  },
  cardHeading: {
    ...TYPOGRAPHY.title,
  },
  expiry: {
    ...TYPOGRAPHY.caption,
    marginBottom: SPACING.sm,
  },
  lineList: {
    borderTopWidth: StyleSheet.hairlineWidth,
    paddingTop: SPACING.sm,
    gap: 4,
  },
  lineItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
  },
  meta: {
    ...TYPOGRAPHY.body,
  },
  qtyBold: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '700',
  },
});
