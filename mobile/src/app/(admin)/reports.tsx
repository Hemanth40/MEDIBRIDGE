import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { paymentsApi } from '../../api/paymentsApi';
import { reportsApi } from '../../api/reportsApi';
import { ConfirmModal } from '../../components/ui/ConfirmModal';
import { GlassCard } from '../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../components/ui/SkeletonBox';
import { ErrorStateView } from '../../components/ui/StateViews';
import { StatusPill } from '../../components/ui/StatusPill';
import { useToast } from '../../components/ui/ToastProvider';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { PartnerSettlement, RefundRecord } from '../../types/phase8';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../utils/format';

function MetricTile({ label, value }: { label: string; value: string | number }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.tile, { backgroundColor: palette.surfaceLow, borderColor: palette.borderSubtle }]}>
      <Text style={[styles.tileLabel, { color: palette.textSecondary }]}>{label}</Text>
      <Text style={[styles.tileValue, { color: palette.textPrimary, fontVariant: ['tabular-nums'] }]}>
        {value}
      </Text>
    </View>
  );
}

export default function AdminReportsScreen() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [refundTarget, setRefundTarget] = useState<RefundRecord | null>(null);
  const [settleTarget, setSettleTarget] = useState<{
    item: PartnerSettlement;
    nextStatus: 'APPROVED' | 'SETTLED';
  } | null>(null);

  const reportQuery = useQuery({
    queryKey: ['admin', 'reports', 'summary'],
    queryFn: reportsApi.getAdminSummary,
  });
  const refundsQuery = useQuery({
    queryKey: ['admin', 'refunds'],
    queryFn: paymentsApi.listAdminRefunds,
  });
  const settlementsQuery = useQuery({
    queryKey: ['admin', 'settlements'],
    queryFn: paymentsApi.listAdminSettlements,
  });

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'refunds'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'settlements'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'orders'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'order'] }),
    ]);
  };

  const refundMutation = useMutation({
    mutationFn: ({ id, ref }: { id: string; ref?: string }) =>
      paymentsApi.processRefund(id, ref),
    onSuccess: async () => {
      await refreshAll();
      setRefundTarget(null);
      showSuccess('Refund processed & order billing synchronized.');
    },
    onError: (err) => showError(err, 'Could not process refund.'),
  });

  const settleMutation = useMutation({
    mutationFn: ({
      id,
      status,
    }: {
      id: string;
      status: 'APPROVED' | 'SETTLED';
    }) => paymentsApi.updateSettlementStatus(id, status),
    onSuccess: async (_res, vars) => {
      await refreshAll();
      setSettleTarget(null);
      showSuccess(`Settlement marked ${vars.status.toLowerCase()}.`);
    },
    onError: (err) => showError(err, 'Could not update partner settlement.'),
  });

  const rep = reportQuery.data;

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={reportQuery.isRefetching || refundsQuery.isRefetching}
        onRefresh={() => void refreshAll()}
      >
        <ScreenHeader
          showBack
          backLabel="Dashboard"
          title="Operations & Finance"
          subtitle="Orders, revenue, stock health, delivery KPIs & payouts"
        />

        {reportQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={120} />
          </GlassCard>
        ) : reportQuery.isError || !rep ? (
          <ErrorStateView
            message="Unable to load admin reports."
            onRetry={() => void reportQuery.refetch()}
          />
        ) : (
          <>
            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Order Lifecycle
              </Text>
              <View style={styles.tileGrid}>
                <MetricTile label="Total Orders" value={rep.orders.total_orders} />
                <MetricTile label="Pending / Approved" value={`${rep.orders.pending_review + rep.orders.awaiting_pharmacist} / ${rep.orders.approved}`} />
                <MetricTile
                  label="Active Fulfilment"
                  value={
                    rep.orders.processing +
                    rep.orders.partially_fulfilled +
                    rep.orders.out_for_delivery
                  }
                />
                <MetricTile label="Completed" value={rep.orders.completed} />
              </View>
            </GlassCard>

            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Cancellations &amp; Refunds Summary
              </Text>
              <View style={styles.tileGrid}>
                <MetricTile
                  label="Cancelled / Rejected"
                  value={rep.cancellations.cancelled_or_rejected_orders}
                />
                <MetricTile
                  label="Refund Pending / Done"
                  value={`${rep.cancellations.refund_pending_orders} / ${rep.cancellations.refunded_orders}`}
                />
              </View>
              {rep.cancellations.recent_reasons.length > 0 ? (
                <View style={{ marginTop: SPACING.sm, gap: 4 }}>
                  {rep.cancellations.recent_reasons.map((r, idx) => (
                    <Text key={idx} style={[styles.rowLine, { color: palette.textSecondary }]}>
                      • {r}
                    </Text>
                  ))}
                </View>
              ) : null}
            </GlassCard>

            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Revenue & Payouts
              </Text>
              <View style={styles.tileGrid}>
                <MetricTile label="Gross Value" value={formatINR(rep.revenue.gross_order_value)} />
                <MetricTile label="Captured" value={formatINR(rep.revenue.captured_revenue)} />
                <MetricTile label="Online vs COD" value={`${formatINR(rep.revenue.online_captured)} / ${formatINR(rep.revenue.cod_captured)}`} />
                <MetricTile label="Refunds (Pend/Done)" value={`${formatINR(rep.revenue.refund_pending_amount)} / ${formatINR(rep.revenue.refunded_amount)}`} />
                <MetricTile label="Partner Net Payable" value={formatINR(rep.partner_sourcing.settlements_net_payable)} />
              </View>
            </GlassCard>

            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Inventory, Sourcing & Delivery
              </Text>
              <View style={styles.tileGrid}>
                <MetricTile label="Hub Avail / Total" value={`${rep.inventory.hub_available_units} / ${rep.inventory.hub_total_units}`} />
                <MetricTile
                  label="Low / Exp / Expired"
                  value={`${rep.inventory.low_stock_medicines} / ${rep.inventory.expiring_within_30d_batches} / ${rep.inventory.expired_batches_with_stock}`}
                />
                <MetricTile
                  label="Sourcing (Done/Rej/All)"
                  value={`${rep.partner_sourcing.completed}/${rep.partner_sourcing.rejected}/${rep.partner_sourcing.total_requests}`}
                />
                <MetricTile
                  label="Deliveries (Done/Active/OTP)"
                  value={`${rep.delivery_performance.delivered_count}/${rep.delivery_performance.active_deliveries}/${rep.delivery_performance.otp_verified_count}`}
                />
              </View>
              {rep.delivery_performance.avg_estimated_distance_m != null ? (
                <Text style={[styles.rowLine, { color: palette.textMuted, marginTop: SPACING.sm }]}>
                  Avg Estimated Route Distance:{' '}
                  {(rep.delivery_performance.avg_estimated_distance_m / 1000).toFixed(1)} km
                </Text>
              ) : null}
            </GlassCard>

            {rep.top_medicines.length > 0 ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Top Medicine Sales
                </Text>
                {rep.top_medicines.map((m) => (
                  <View key={m.medicine_id} style={styles.itemRow}>
                    <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                      {m.medicine_name} ({m.strength})
                    </Text>
                    <Text style={[styles.rowLine, { color: palette.accentText }]}>
                      {m.units_sold} units · {formatINR(m.revenue)}
                    </Text>
                  </View>
                ))}
              </GlassCard>
            ) : null}
          </>
        )}

        {refundsQuery.isError ? (
          <ErrorStateView
            message="Failed to load customer refunds."
            onRetry={() => void refundsQuery.refetch()}
          />
        ) : (refundsQuery.data?.length ?? 0) > 0 ? (
          <View style={{ marginBottom: SPACING.md }}>
            <Text style={[styles.groupTitle, { color: palette.textPrimary }]}>
              Customer Refunds ({refundsQuery.data?.length})
            </Text>
            {refundsQuery.data?.map((r) => (
              <GlassCard key={r.id} style={styles.card}>
                <View style={styles.between}>
                  <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                    {r.order_number ?? r.order_id.slice(0, 8)} · {formatINR(r.amount)}
                  </Text>
                  <StatusPill
                    label={humanizeStatus(r.status)}
                    tone={getStatusTone(r.status)}
                  />
                </View>
                <Text style={[styles.rowLine, { color: palette.textSecondary }]}>
                  {r.reason}
                  {r.external_refund_ref ? ` · Ref: ${r.external_refund_ref}` : ''}
                </Text>
                {r.status === 'PENDING' ? (
                  <View style={[styles.cardFooter, { borderTopColor: palette.divider }]}>
                    <PrimaryButton
                      title="Process Refund"
                      size="sm"
                      onPress={() => setRefundTarget(r)}
                    />
                  </View>
                ) : null}
              </GlassCard>
            ))}
          </View>
        ) : null}

        {settlementsQuery.isError ? (
          <ErrorStateView
            message="Failed to load partner settlements."
            onRetry={() => void settlementsQuery.refetch()}
          />
        ) : (settlementsQuery.data?.length ?? 0) > 0 ? (
          <View style={{ marginBottom: SPACING.md }}>
            <Text style={[styles.groupTitle, { color: palette.textPrimary }]}>
              Partner Settlements ({settlementsQuery.data?.length})
            </Text>
            {settlementsQuery.data?.map((s) => (
              <GlassCard key={s.id} style={styles.card}>
                <View style={styles.between}>
                  <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                    {s.partner_pharmacy_name ?? 'Partner'} · {s.package_code ?? s.order_number ?? ''}
                  </Text>
                  <StatusPill
                    label={humanizeStatus(s.status)}
                    tone={getStatusTone(s.status)}
                  />
                </View>
                <Text style={[styles.rowLine, { color: palette.textSecondary }]}>
                  Gross {formatINR(s.gross_amount)} · Fee {formatINR(s.commission_amount)} · Net Payable{' '}
                  {formatINR(s.net_payable)}
                </Text>
                {s.settled_at ? (
                  <Text style={[styles.rowLine, { color: palette.textMuted }]}>
                    Settled {formatDateTime(s.settled_at)}
                  </Text>
                ) : null}
                {s.status === 'PENDING' ? (
                  <View style={[styles.cardFooter, { borderTopColor: palette.divider }]}>
                    <PrimaryButton
                      title="Approve Payout"
                      variant="secondary"
                      size="sm"
                      onPress={() => setSettleTarget({ item: s, nextStatus: 'APPROVED' })}
                    />
                  </View>
                ) : s.status === 'APPROVED' ? (
                  <View style={[styles.cardFooter, { borderTopColor: palette.divider }]}>
                    <PrimaryButton
                      title="Mark Settled"
                      size="sm"
                      onPress={() => setSettleTarget({ item: s, nextStatus: 'SETTLED' })}
                    />
                  </View>
                ) : null}
              </GlassCard>
            ))}
          </View>
        ) : null}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(refundTarget)}
        title={`Process refund (${formatINR(refundTarget?.amount)})?`}
        description="Record the gateway or bank transfer reference to mark this customer refund complete."
        confirmLabel="Confirm Refund"
        variant="primary"
        requireTextInput
        inputLabel="External Refund Reference"
        inputPlaceholder="e.g. RFD-NEFT-88412"
        minInputLength={3}
        loading={refundMutation.isPending}
        onCancel={() => setRefundTarget(null)}
        onConfirm={(ref) => {
          if (!refundTarget) return;
          refundMutation.mutate({ id: refundTarget.id, ref });
        }}
      />

      <ConfirmModal
        visible={Boolean(settleTarget)}
        title={
          settleTarget?.nextStatus === 'APPROVED'
            ? 'Approve partner payout?'
            : 'Mark settlement paid (SETTLED)?'
        }
        description={
          settleTarget
            ? `${settleTarget.item.partner_pharmacy_name ?? 'Partner'} · Net Payable ${formatINR(settleTarget.item.net_payable)}`
            : ''
        }
        confirmLabel={
          settleTarget?.nextStatus === 'APPROVED' ? 'Approve' : 'Mark Settled'
        }
        variant="primary"
        loading={settleMutation.isPending}
        onCancel={() => setSettleTarget(null)}
        onConfirm={() => {
          if (!settleTarget) return;
          settleMutation.mutate({
            id: settleTarget.item.id,
            status: settleTarget.nextStatus,
          });
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: { paddingHorizontal: SPACING.lg, paddingBottom: SPACING.xxxl },
  groupTitle: { ...TYPOGRAPHY.h2, marginBottom: SPACING.sm },
  sectionTitle: { ...TYPOGRAPHY.title, marginBottom: SPACING.sm },
  card: { marginBottom: SPACING.md },
  tileGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm },
  tile: {
    width: '48.5%',
    borderRadius: RADII.control,
    borderWidth: 1,
    padding: SPACING.md,
  },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  tileLabel: { ...TYPOGRAPHY.micro },
  tileValue: { ...TYPOGRAPHY.title, fontWeight: '700', marginTop: 4 },
  rowLine: { ...TYPOGRAPHY.caption, marginTop: 2 },
  between: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  itemRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 4,
  },
  itemName: { ...TYPOGRAPHY.bodyMedium, fontWeight: '600', flex: 1 },
});
