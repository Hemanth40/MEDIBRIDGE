import React, { useMemo, useState } from 'react';
import {
  FlatList,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { ClipboardCheck, FileText } from 'lucide-react-native';
import { ordersApi } from '../../../api/ordersApi';
import { prescriptionsApi } from '../../../api/prescriptionsApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { GlassCard } from '../../../components/ui/GlassCard';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SegmentedControl } from '../../../components/ui/SegmentedControl';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { Order } from '../../../types/commerce';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../../utils/format';

const ORDER_FILTERS = [
  'ALL',
  'INTERVENTION',
  'PENDING_REVIEW',
  'AWAITING_PHARMACIST',
  'APPROVED',
  'PROCESSING',
  'PARTIALLY_FULFILLED',
  'OUT_FOR_DELIVERY',
  'COMPLETED',
  'REJECTED',
  'CANCELLED',
  'REFUND_PENDING',
  'REFUNDED',
] as const;

export default function AdminOrdersQueueTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const params = useLocalSearchParams<{ initialTab?: string }>();

  const [manualTab, setManualTab] = useState<'ORDERS' | 'RX'>('ORDERS');
  const tab: 'ORDERS' | 'RX' =
    params.initialTab === 'RX' || params.initialTab === 'ORDERS'
      ? params.initialTab
      : manualTab;
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [decisionModal, setDecisionModal] = useState<{
    order: Order;
    decision: 'APPROVED' | 'REJECTED';
  } | null>(null);

  const ordersQuery = useQuery({
    queryKey: ['admin', 'orders'],
    queryFn: () => ordersApi.listAdminOrders(),
  });

  const rxQuery = useQuery({
    queryKey: ['admin', 'prescriptions', 'queue'],
    queryFn: () => prescriptionsApi.listAdminQueue(),
  });
  const policyQuery = useQuery({
    queryKey: ['orders', 'policy'],
    queryFn: ordersApi.getOrderPolicy,
  });
  const allowWithoutRx =
    policyQuery.data?.allow_orders_without_prescription ?? false;

  const reviewMutation = useMutation({
    mutationFn: ({
      orderId,
      decision,
      remarks,
    }: {
      orderId: string;
      decision: 'APPROVED' | 'REJECTED';
      remarks?: string;
    }) => ordersApi.adminReviewOrder(orderId, { decision, remarks }),
    onSuccess: async (_res, vars) => {
      setDecisionModal(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin', 'orders'] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
      ]);
      showSuccess(`Order ${vars.decision.toLowerCase()}.`);
    },
    onError: (err) => showError(err, 'Unable to update order decision.'),
  });

  const allOrders = useMemo(() => ordersQuery.data ?? [], [ordersQuery.data]);
  const filteredOrders = useMemo(() => {
    if (statusFilter === 'ALL') return allOrders;
    if (statusFilter === 'INTERVENTION') {
      return allOrders.filter((o) => o.needs_intervention);
    }
    return allOrders.filter((o) => o.status === statusFilter);
  }, [allOrders, statusFilter]);

  const rxList = rxQuery.data ?? [];
  const pendingRxCount = rxList.filter((r) => r.status === 'NEEDS_REVIEW').length;

  return (
    <ScreenBackground withBottomInset={false}>
      <View style={styles.headerArea}>
        <ScreenHeader
          title="Pharmacist Queue"
          subtitle="Approve orders, verify prescriptions & coordinate packages"
          showBell
        />

        <SegmentedControl
          options={[
            { key: 'ORDERS', label: 'Orders', badge: allOrders.length },
            {
              key: 'RX',
              label: pendingRxCount > 0 ? `Rx Queue (${pendingRxCount} pending)` : 'Rx Queue',
              badge: rxList.length,
            },
          ]}
          value={tab}
          onChange={(nextTab) => {
            setManualTab(nextTab);
            if (params.initialTab) {
              router.setParams({ initialTab: undefined });
            }
          }}
        />

        {tab === 'ORDERS' ? (
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.chipsRow}
          >
            {ORDER_FILTERS.map((f) => {
              const active = statusFilter === f;
              return (
                <Pressable
                  key={f}
                  onPress={() => setStatusFilter(f)}
                  style={[
                    styles.filterChip,
                    {
                      borderColor: active
                      ? palette.accentPrimary
                      : palette.borderSubtle,
                    backgroundColor: active
                      ? palette.accentPrimary
                      : palette.surfaceGlass,
                  },
                ]}
              >
                <Text
                  style={{
                    ...TYPOGRAPHY.micro,
                    color: active ? palette.accentPrimaryText : palette.textSecondary,
                  }}
                >
                  {f === 'ALL' ? 'All Orders' : humanizeStatus(f)}
                </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        ) : null}
      </View>

      {tab === 'RX' ? (
        rxQuery.isLoading ? (
          <View style={styles.listPad}>
            <GlassCard>
              <SkeletonBox height={20} width="60%" style={{ marginBottom: 10 }} />
              <SkeletonBox height={14} width="80%" />
            </GlassCard>
          </View>
        ) : rxQuery.isError ? (
          <View style={styles.listPad}>
            <ErrorStateView
              message="Could not fetch prescription review queue."
              onRetry={() => void rxQuery.refetch()}
            />
          </View>
        ) : (
          <FlatList
            data={rxList}
            keyExtractor={(item) => item.id}
            contentContainerStyle={styles.listPad}
            refreshControl={
              <RefreshControl
                refreshing={rxQuery.isRefetching}
                onRefresh={() => void rxQuery.refetch()}
                tintColor={palette.accentPrimary}
                colors={[palette.accentPrimary]}
              />
            }
            ListEmptyComponent={
              <EmptyStateView
                icon={<FileText size={24} color={palette.accentPrimary} />}
                title="Prescription queue is empty"
                description="Uploaded customer prescriptions will appear here for pharmacist verification."
              />
            }
            renderItem={({ item: rx }) => (
              <GlassCard style={styles.card}>
                <View style={styles.rowBetween}>
                  <Text
                    style={[styles.orderNum, { color: palette.textPrimary }]}
                    numberOfLines={1}
                  >
                    {rx.original_filename}
                  </Text>
                  <StatusPill
                    label={humanizeStatus(rx.status)}
                    tone={getStatusTone(rx.status)}
                  />
                </View>
                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                  Uploaded {formatDateTime(rx.created_at)} · Items: {rx.items.length} · Unmatched:{' '}
                  {rx.unmatched_count}
                </Text>
                <View
                  style={[
                    styles.cardFooter,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  <PrimaryButton
                    title={
                      rx.status === 'NEEDS_REVIEW'
                        ? 'Open Clinical Review'
                        : 'Inspect Decision'
                    }
                    variant={rx.status === 'NEEDS_REVIEW' ? 'primary' : 'secondary'}
                    size="sm"
                    onPress={() =>
                      router.push({
                        pathname: '/(admin)/prescriptions/[id]',
                        params: { id: rx.id },
                      })
                    }
                  />
                </View>
              </GlassCard>
            )}
          />
        )
      ) : ordersQuery.isLoading ? (
        <View style={styles.listPad}>
          <GlassCard>
            <SkeletonBox height={20} width="60%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={14} width="80%" />
          </GlassCard>
        </View>
      ) : ordersQuery.isError ? (
        <View style={styles.listPad}>
          <ErrorStateView
            message="Failed to load admin orders."
            onRetry={() => void ordersQuery.refetch()}
          />
        </View>
      ) : (
        <FlatList
          data={filteredOrders}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.listPad}
          refreshControl={
            <RefreshControl
              refreshing={ordersQuery.isRefetching}
              onRefresh={() => void ordersQuery.refetch()}
              tintColor={palette.accentPrimary}
              colors={[palette.accentPrimary]}
            />
          }
          ListEmptyComponent={
            <EmptyStateView
              icon={<ClipboardCheck size={24} color={palette.accentPrimary} />}
              title="No matching orders"
              description="Orders placed from customer checkout appear here immediately."
            />
          }
          renderItem={({ item: order }) => (
            <GlassCard style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.orderNum, { color: palette.textPrimary }]}>
                  #{order.order_number}
                </Text>
                <StatusPill
                  label={humanizeStatus(order.status)}
                  tone={getStatusTone(order.status)}
                />
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {formatINR(order.total_amount)} · {order.items.length} item(s) ·{' '}
                {order.requires_prescription ? 'Rx Required' : 'OTC'}
                {(order.fulfilments?.length ?? 0) > 0
                  ? ` · ${order.fulfilments?.length} pkg(s)`
                  : ''}
              </Text>

              {order.needs_intervention ? (
                <View style={{ marginBottom: SPACING.sm, gap: 4 }}>
                  <StatusPill label="INTERVENTION REQUIRED" tone="danger" />
                  {order.intervention_reason ? (
                    <Text style={[styles.rxLockNote, { color: palette.statusDanger }]}>
                      {order.intervention_reason}
                    </Text>
                  ) : null}
                </View>
              ) : null}

              {order.requires_prescription &&
              order.status === 'AWAITING_PHARMACIST' ? (
                <Text style={[styles.rxLockNote, { color: palette.statusWarning }]}>
                  {order.prescription_id
                    ? 'Awaiting pharmacist review of linked prescription.'
                    : allowWithoutRx
                      ? 'Ready for pharmacist approval.'
                      : 'Waiting for customer to attach a verified prescription.'}
                </Text>
              ) : null}

              <View
                style={[
                  styles.cardFooter,
                  { borderTopColor: palette.divider },
                ]}
              >
                {order.prescription_id ? (
                  <PrimaryButton
                    title="Inspect Rx"
                    variant="secondary"
                    size="sm"
                    leftIcon={<FileText size={14} color={palette.accentPrimary} />}
                    onPress={() =>
                      router.push({
                        pathname: '/(admin)/prescriptions/[id]',
                        params: { id: order.prescription_id! },
                      })
                    }
                  />
                ) : null}

                {order.status === 'PENDING_REVIEW' ||
                order.status === 'AWAITING_PHARMACIST' ? (
                  <PrimaryButton
                    title="Reject"
                    variant="destructive"
                    size="sm"
                    onPress={() =>
                      setDecisionModal({ order, decision: 'REJECTED' })
                    }
                  />
                ) : null}

                {(order.status === 'PENDING_REVIEW' ||
                  (allowWithoutRx &&
                    !order.prescription_id &&
                    order.status === 'AWAITING_PHARMACIST')) ? (
                  <PrimaryButton
                    title={order.requires_prescription ? 'Approve Order' : 'Approve OTC'}
                    variant="primary"
                    size="sm"
                    onPress={() =>
                      setDecisionModal({ order, decision: 'APPROVED' })
                    }
                  />
                ) : null}

                <PrimaryButton
                  title={
                    order.needs_intervention
                      ? 'Resolve Fulfilment'
                      : order.status === 'APPROVED' &&
                          (order.fulfilments?.length ?? 0) === 0
                        ? 'Allocate & Split'
                        : `Inspect (${order.fulfilments?.length ?? 0})`
                  }
                  variant={
                    order.needs_intervention || order.status === 'APPROVED'
                      ? 'primary'
                      : 'secondary'
                  }
                  size="sm"
                  onPress={() =>
                    router.push({
                      pathname: '/(admin)/orders/[id]',
                      params: { id: order.id },
                    })
                  }
                />
              </View>
            </GlassCard>
          )}
        />
      )}

      <ConfirmModal
        visible={Boolean(decisionModal)}
        title={
          decisionModal?.decision === 'APPROVED'
            ? `Approve order #${decisionModal.order.order_number}?`
            : `Reject order #${decisionModal?.order.order_number ?? ''}?`
        }
        description={
          decisionModal?.decision === 'APPROVED'
            ? decisionModal.order.requires_prescription
              ? 'This order will advance to APPROVED so hub and partner allocation can begin.'
              : 'This OTC order will advance to APPROVED so hub and partner allocation can begin.'
            : 'Provide a clear reason to record on the order and notify the customer.'
        }
        confirmLabel={
          decisionModal?.decision === 'APPROVED' ? 'Approve Order' : 'Reject Order'
        }
        variant={decisionModal?.decision === 'APPROVED' ? 'primary' : 'danger'}
        requireTextInput={decisionModal?.decision === 'REJECTED'}
        inputLabel="Rejection Reason"
        inputPlaceholder="e.g. Unserviceable area or policy violation"
        minInputLength={3}
        loading={reviewMutation.isPending}
        onCancel={() => setDecisionModal(null)}
        onConfirm={(remarks) => {
          if (!decisionModal) return;
          reviewMutation.mutate({
            orderId: decisionModal.order.id,
            decision: decisionModal.decision,
            remarks: remarks || undefined,
          });
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  headerArea: { paddingHorizontal: SPACING.lg },
  chipsRow: { gap: SPACING.xs, paddingBottom: SPACING.sm },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  filterChip: {
    paddingHorizontal: SPACING.md,
    paddingVertical: 7,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  listPad: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.xs,
    paddingBottom: SPACING.xxxl,
  },
  card: { marginBottom: SPACING.md },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  orderNum: { ...TYPOGRAPHY.title, flex: 1 },
  meta: { ...TYPOGRAPHY.caption, marginBottom: SPACING.sm },
  btnRow: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.xs },
  rxLockNote: { ...TYPOGRAPHY.caption, marginTop: 4 },
});
