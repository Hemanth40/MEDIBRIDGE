import React, { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import {
  AlertTriangle,
  Bike,
  Building2,
  FileText,
  Package,
  Warehouse,
} from 'lucide-react-native';
import { adminApi } from '../../../api/adminApi';
import { deliveryApi } from '../../../api/deliveryApi';
import { fulfilmentApi } from '../../../api/fulfilmentApi';
import { ordersApi } from '../../../api/ordersApi';
import { procurementApi } from '../../../api/procurementApi';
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
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import { useTheme } from '../../../theme/ThemeContext';
import { Fulfilment } from '../../../types/commerce';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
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

export default function AdminOrderFulfilmentWorkbench() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const { id } = useLocalSearchParams<{ id: string }>();
  const queryClient = useQueryClient();

  const [preferredPartnerId, setPreferredPartnerId] = useState<string | null>(null);
  const [lineOverrides, setLineOverrides] = useState<Record<string, string>>({});
  const [reassignPkgId, setReassignPkgId] = useState<string | null>(null);
  const [assigningPkgId, setAssigningPkgId] = useState<string | null>(null);
  const [showManualSource, setShowManualSource] = useState(false);
  const [confirmCancelOrder, setConfirmCancelOrder] = useState(false);
  const [decisionModal, setDecisionModal] = useState<'APPROVED' | 'REJECTED' | null>(null);

  const orderQuery = useQuery({
    queryKey: ['admin', 'order', id],
    queryFn: () => ordersApi.getOrder(id),
    enabled: Boolean(id),
  });

  const policyQuery = useQuery({
    queryKey: ['orders', 'policy'],
    queryFn: ordersApi.getOrderPolicy,
  });

  const deliveriesQuery = useQuery({
    queryKey: ['admin', 'order', id, 'deliveries'],
    queryFn: () => deliveryApi.listOrderDeliveries(id),
    enabled: Boolean(id) && (orderQuery.data?.fulfilments?.length ?? 0) > 0,
  });

  const driversQuery = useQuery({
    queryKey: ['admin', 'delivery-partners', 'APPROVED'],
    queryFn: () => adminApi.listDeliveryPartners('APPROVED'),
  });

  const approvedPartnersQuery = useQuery({
    queryKey: ['admin', 'partners', 'APPROVED'],
    queryFn: () => adminApi.listPartners('APPROVED'),
    enabled: showManualSource,
  });

  const planQuery = useQuery({
    queryKey: ['admin', 'order', id, 'plan', preferredPartnerId],
    queryFn: () => fulfilmentApi.getAllocationPlan(id, preferredPartnerId ?? undefined),
    enabled: Boolean(id) && orderQuery.data?.status === 'APPROVED',
  });

  const candidatesQuery = useQuery({
    queryKey: ['admin', 'fulfilment', reassignPkgId, 'candidates'],
    queryFn: () => fulfilmentApi.listPackageCandidates(reassignPkgId!),
    enabled: Boolean(reassignPkgId),
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'order', id] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'order', id, 'plan'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'order', id, 'deliveries'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'orders'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit-logs'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'refunds'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  };

  const handleWsEvent = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'order', id] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'order', id, 'deliveries'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  }, [queryClient, id]);

  useDeliveryWebSocket('admin:ops', handleWsEvent);

  const reviewOrderMutation = useMutation({
    mutationFn: ({
      decision,
      remarks,
    }: {
      decision: 'APPROVED' | 'REJECTED';
      remarks?: string;
    }) => ordersApi.adminReviewOrder(id, { decision, remarks }),
    onSuccess: async (_res, vars) => {
      setDecisionModal(null);
      await invalidateAll();
      showSuccess(`Order ${vars.decision.toLowerCase()}.`);
    },
    onError: (err) => showError(err, 'Unable to submit order decision.'),
  });

  const manualProcureMutation = useMutation({
    mutationFn: (partnerId: string) =>
      procurementApi.createManualRequest({
        order_id: id,
        partner_pharmacy_id: partnerId,
        items: (orderQuery.data?.items ?? []).map((it) => ({
          order_item_id: it.id,
          requested_qty: it.quantity,
        })),
        remarks: 'Manual pharmacist sourcing request from order workbench',
      }),
    onSuccess: async (req) => {
      setShowManualSource(false);
      await invalidateAll();
      showSuccess(`Manual sourcing request ${req.request_code} sent.`);
    },
    onError: (err) => showError(err, 'Unable to create manual sourcing request.'),
  });

  const assignRiderMutation = useMutation({
    mutationFn: ({
      fulfilmentId,
      driverId,
    }: {
      fulfilmentId: string;
      driverId: string;
    }) => deliveryApi.assignDeliveryPartner(fulfilmentId, driverId),
    onSuccess: async (del) => {
      await invalidateAll();
      setAssigningPkgId(null);
      showSuccess(`Assigned ${del.delivery_code} (${del.pickup_type}) to rider.`);
    },
    onError: (err) => showError(err, 'Unable to assign rider.'),
  });

  const allocateMutation = useMutation({
    mutationFn: () =>
      fulfilmentApi.allocateOrder(id, {
        preferred_partner_id: preferredPartnerId,
        partner_overrides:
          Object.keys(lineOverrides).length > 0 ? lineOverrides : undefined,
      }),
    onSuccess: async (res) => {
      await invalidateAll();
      if (res.allocated) {
        showSuccess(
          `Created ${res.packages.length} package(s)${
            res.procurement_requests_created.length
              ? ` · Sent ${res.procurement_requests_created.join(', ')}`
              : ''
          }`
        );
      } else {
        showError(
          new Error(
            res.intervention_reason ?? 'Intervention required before allocation.'
          )
        );
      }
    },
    onError: (err) => showError(err, 'Allocation failed.'),
  });

  const reassignMutation = useMutation({
    mutationFn: ({
      fulfilmentId,
      partnerId,
    }: {
      fulfilmentId: string;
      partnerId: string;
    }) => fulfilmentApi.reassignPartner(fulfilmentId, { partner_pharmacy_id: partnerId }),
    onSuccess: async (pkg) => {
      await invalidateAll();
      setReassignPkgId(null);
      showSuccess(`Reassigned ${pkg.package_code} to ${pkg.partner_pharmacy_name ?? 'partner'}.`);
    },
    onError: (err) => showError(err, 'Unable to reassign partner.'),
  });

  const hubAdvanceMutation = useMutation({
    mutationFn: ({
      fulfilmentId,
      targetStatus,
    }: {
      fulfilmentId: string;
      targetStatus: 'PREPARING' | 'READY_FOR_PICKUP';
    }) => fulfilmentApi.advanceHubPackage(fulfilmentId, { target_status: targetStatus }),
    onSuccess: async (pkg) => {
      await invalidateAll();
      showSuccess(`${pkg.package_code} updated to ${humanizeStatus(pkg.status)}.`);
    },
    onError: (err) => showError(err, 'Unable to advance Hub package.'),
  });

  const cancelMutation = useMutation({
    mutationFn: (reason: string) => ordersApi.cancelOrder(id, reason),
    onSuccess: async () => {
      await invalidateAll();
      setConfirmCancelOrder(false);
      showSuccess('Order cancelled & reservations released.');
    },
    onError: (err) => showError(err, 'Unable to cancel order.'),
  });

  const order = orderQuery.data;
  const allowWithoutRx =
    policyQuery.data?.allow_orders_without_prescription ?? false;
  const packages: Fulfilment[] = order?.fulfilments ?? [];
  const showAllocationPlan =
    order?.status === 'APPROVED' &&
    packages.filter((p) => p.status !== 'CANCELLED').length === 0;
  const hasActiveTransit = Boolean(
    packages.some((f) => ['PICKED_UP', 'OUT_FOR_DELIVERY'].includes(f.status)) ||
      (deliveriesQuery.data ?? []).some((d) =>
        ['PICKED_UP', 'IN_TRANSIT', 'ARRIVED_AT_CUSTOMER', 'AWAITING_POD'].includes(d.status)
      )
  );
  const canCancel = Boolean(
    order && !NON_CANCELLABLE_STATUSES.has(order.status) && !hasActiveTransit
  );

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={orderQuery.isRefetching || deliveriesQuery.isRefetching}
        onRefresh={() => void invalidateAll()}
      >
        <ScreenHeader
          showBack
          backLabel="Orders Queue"
          title={order ? `#${order.order_number}` : 'Order Workbench'}
        />

        {orderQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={22} width="55%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={64} />
          </GlassCard>
        ) : orderQuery.isError || !order ? (
          <ErrorStateView
            message="Failed to load order fulfilment workbench."
            onRetry={() => void orderQuery.refetch()}
          />
        ) : (
          <>
            <GlassCard elevated style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.title, { color: palette.textPrimary }]}>
                  {order.order_number}
                </Text>
                <StatusPill
                  label={humanizeStatus(order.status)}
                  tone={getStatusTone(order.status)}
                />
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                Total {formatINR(order.total_amount)} · {order.items.length} line item(s) ·{' '}
                {humanizeStatus(order.handover_mode)}
              </Text>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {order.requires_prescription ? 'Rx Required' : 'OTC Order'} ·{' '}
                {order.payment_method} ({humanizeStatus(order.payment_status)})
              </Text>

              {order.cancellation_reason ? (
                <Text style={[styles.meta, { color: palette.statusDanger, marginTop: 4 }]}>
                  Cancellation Reason: {order.cancellation_reason}
                </Text>
              ) : null}

              {order.needs_intervention ? (
                <View
                  style={[
                    styles.alertBox,
                    {
                      backgroundColor: palette.statusDangerSoft,
                      borderColor: palette.statusDanger,
                    },
                  ]}
                >
                  <AlertTriangle size={18} color={palette.statusDanger} />
                  <View style={{ flex: 1 }}>
                    <Text
                      style={{
                        ...TYPOGRAPHY.caption,
                        fontWeight: '700',
                        color: palette.statusDanger,
                      }}
                    >
                      Administrator Intervention Required
                    </Text>
                    <Text style={{ ...TYPOGRAPHY.caption, color: palette.textPrimary }}>
                      {order.intervention_reason ?? 'Manual stock or partner selection needed.'}
                    </Text>
                  </View>
                </View>
              ) : null}

              {order.status === 'PENDING_REVIEW' ||
              order.status === 'AWAITING_PHARMACIST' ? (
                <View style={styles.actionRow}>
                  {order.prescription_id ? (
                    <PrimaryButton
                      title="Inspect Rx"
                      variant="secondary"
                      size="sm"
                      leftIcon={<FileText size={14} color={palette.accentPrimary} />}
                      style={{ flex: 1 }}
                      onPress={() =>
                        router.push({
                          pathname: '/(admin)/prescriptions/[id]',
                          params: { id: order.prescription_id! },
                        })
                      }
                    />
                  ) : null}
                  <PrimaryButton
                    title="Reject"
                    variant="destructive"
                    size="sm"
                    style={{ flex: 1 }}
                    loading={reviewOrderMutation.isPending}
                    onPress={() => setDecisionModal('REJECTED')}
                  />
                  {(order.status === 'PENDING_REVIEW' ||
                    (allowWithoutRx && !order.prescription_id)) ? (
                    <PrimaryButton
                      title="Approve"
                      variant="primary"
                      size="sm"
                      style={{ flex: 1 }}
                      loading={reviewOrderMutation.isPending}
                      onPress={() => setDecisionModal('APPROVED')}
                    />
                  ) : null}
                </View>
              ) : null}
            </GlassCard>

            {!showAllocationPlan && packages.length === 0 && order.items.length > 0 ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Ordered Medicines ({order.items.length})
                </Text>
                {order.items.map((it) => (
                  <View key={it.id} style={styles.pkgItemRow}>
                    <Package size={14} color={palette.textMuted} />
                    <Text style={[styles.pkgItemText, { color: palette.textPrimary }]}>
                      {it.medicine_name_snapshot} ({it.strength_snapshot}) × {it.quantity}
                    </Text>
                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                      {formatINR(it.line_total)}
                    </Text>
                  </View>
                ))}
              </GlassCard>
            ) : null}

            {showAllocationPlan ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Allocation Plan (Hub-First + Partner Split)
                </Text>
                {planQuery.isLoading ? (
                  <SkeletonBox height={80} />
                ) : planQuery.isError ? (
                  <ErrorStateView
                    message="Unable to calculate allocation plan."
                    onRetry={() => void planQuery.refetch()}
                  />
                ) : planQuery.data ? (
                  <>
                    {planQuery.data.lines.map((line) => (
                      <View key={line.order_item_id} style={styles.lineBox}>
                        <View style={styles.rowBetween}>
                          <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                            {line.medicine_name} ({line.strength}) × {line.requested_qty}
                          </Text>
                          <StatusPill
                            label={
                              line.uncovered_qty > 0
                                ? `SHORT ${line.uncovered_qty}`
                                : line.partner_needed_qty > 0 && line.hub_allocated_qty > 0
                                  ? 'SPLIT'
                                  : line.hub_allocated_qty > 0
                                    ? 'HUB'
                                    : 'PARTNER'
                            }
                            tone={
                              line.uncovered_qty > 0
                                ? 'danger'
                                : line.hub_allocated_qty > 0
                                  ? 'success'
                                  : 'info'
                            }
                          />
                        </View>
                        <Text style={[styles.meta, { color: palette.textSecondary }]}>
                          Hub avail: {line.hub_available_qty} · Hub alloc: {line.hub_allocated_qty}
                          {line.partner_needed_qty > 0
                            ? ` · Partner needed: ${line.partner_needed_qty}${
                                line.recommended_partner_name
                                  ? ` → ${line.recommended_partner_name}`
                                  : ' (No eligible stock)'
                              }`
                            : ''}
                        </Text>

                        {line.partner_needed_qty > 0 && line.eligible_partners.length > 0 ? (
                          <ScrollView
                            horizontal
                            showsHorizontalScrollIndicator={false}
                            contentContainerStyle={styles.overrideChips}
                          >
                            {line.eligible_partners.map((ep) => {
                              const picked =
                                lineOverrides[line.order_item_id] === ep.partner_pharmacy_id;
                              return (
                                <Pressable
                                  key={ep.partner_pharmacy_id}
                                  onPress={() =>
                                    setLineOverrides((prev) => {
                                      const next = { ...prev };
                                      if (picked) delete next[line.order_item_id];
                                      else next[line.order_item_id] = ep.partner_pharmacy_id;
                                      return next;
                                    })
                                  }
                                  style={[
                                    styles.lineCandChip,
                                    {
                                      backgroundColor: picked
                                        ? palette.accentSoft
                                        : palette.surfaceSubtle,
                                      borderColor: picked
                                        ? palette.borderStrong
                                        : palette.borderSubtle,
                                    },
                                  ]}
                                >
                                  <Text
                                    style={{
                                      ...TYPOGRAPHY.micro,
                                      color: picked
                                        ? palette.accentText
                                        : palette.textSecondary,
                                    }}
                                  >
                                    {ep.pharmacy_name} ({ep.distance_km ? `${ep.distance_km}km` : '—'})
                                  </Text>
                                </Pressable>
                              );
                            })}
                          </ScrollView>
                        ) : null}
                      </View>
                    ))}

                    {planQuery.data.candidate_partners.length > 0 ? (
                      <View style={{ marginTop: SPACING.md }}>
                        <Text style={[styles.subTitle, { color: palette.textSecondary }]}>
                          Order-Level Preferred Partner (Admin Override)
                        </Text>
                        {planQuery.data.candidate_partners.map((cand) => {
                          const selected =
                            preferredPartnerId === cand.partner_pharmacy_id;
                          return (
                            <Pressable
                              key={cand.partner_pharmacy_id}
                              onPress={() =>
                                setPreferredPartnerId(
                                  selected ? null : cand.partner_pharmacy_id
                                )
                              }
                              style={[
                                styles.candRow,
                                {
                                  backgroundColor: selected
                                    ? palette.accentSoft
                                    : palette.surfaceGlass,
                                  borderColor: selected
                                    ? palette.accentPrimary
                                    : palette.borderSubtle,
                                },
                              ]}
                            >
                              <View style={{ flex: 1 }}>
                                <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                                  {cand.pharmacy_name}
                                </Text>
                                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                                  {cand.covered_item_count}/{cand.total_needed_items}{' '}
                                  item(s) · Est {formatINR(cand.estimated_subtotal)}
                                  {cand.distance_km ? ` · ${cand.distance_km} km` : ''}
                                </Text>
                              </View>
                              <StatusPill
                                label={
                                  selected
                                    ? 'Selected'
                                    : cand.covers_all_needed_items
                                      ? 'Full Match'
                                      : 'Partial'
                                }
                                tone={
                                  selected || cand.covers_all_needed_items
                                    ? 'success'
                                    : 'info'
                                }
                              />
                            </Pressable>
                          );
                        })}
                      </View>
                    ) : null}

                    <PrimaryButton
                      title={
                        planQuery.data.can_auto_allocate
                          ? 'Allocate & Dispatch Packages'
                          : 'Run Check & Flag Intervention'
                      }
                      style={{ marginTop: SPACING.md }}
                      loading={allocateMutation.isPending}
                      onPress={() => allocateMutation.mutate()}
                    />
                    {!planQuery.data.can_auto_allocate && order.items.length > 0 ? (
                      <View style={{ marginTop: SPACING.sm, gap: SPACING.xs }}>
                        <PrimaryButton
                          title={
                            showManualSource
                              ? 'Hide Manual Partner Sourcing'
                              : 'Send Manual Partner Sourcing Request'
                          }
                          variant="secondary"
                          size="sm"
                          onPress={() => setShowManualSource((v) => !v)}
                        />
                        {showManualSource ? (
                          approvedPartnersQuery.isLoading ? (
                            <SkeletonBox height={48} />
                          ) : (approvedPartnersQuery.data ?? []).length === 0 ? (
                            <Text style={[styles.meta, { color: palette.textMuted }]}>
                              No approved partner pharmacies registered yet.
                            </Text>
                          ) : (
                            (approvedPartnersQuery.data ?? []).map((p) => (
                              <View
                                key={p.id}
                                style={[
                                  styles.candRow,
                                  {
                                    backgroundColor: palette.surfaceGlass,
                                    borderColor: palette.borderSubtle,
                                  },
                                ]}
                              >
                                <View style={{ flex: 1 }}>
                                  <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                                    {p.pharmacy_name} ({p.operating_status})
                                  </Text>
                                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                                    {p.city} · {p.contact_phone}
                                  </Text>
                                </View>
                                <PrimaryButton
                                  title="Request"
                                  size="sm"
                                  loading={manualProcureMutation.isPending}
                                  onPress={() => manualProcureMutation.mutate(p.id)}
                                />
                              </View>
                            ))
                          )
                        ) : null}
                      </View>
                    ) : null}
                  </>
                ) : null}
              </GlassCard>
            ) : null}

            {deliveriesQuery.isError ? (
              <ErrorStateView
                message="Could not fetch package delivery assignments."
                onRetry={() => void deliveriesQuery.refetch()}
              />
            ) : null}

            {packages.length > 0 ? (
              <View style={{ gap: SPACING.md, marginBottom: SPACING.md }}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Fulfilment Packages ({packages.length})
                </Text>
                {packages.map((pkg) => {
                  const latestReq = pkg.procurement_requests[0];
                  const pkgDel = deliveriesQuery.data?.find(
                    (d) => d.fulfilment_id === pkg.id
                  );
                  const needsReassign =
                    pkg.source_type === 'PARTNER' && pkg.status === 'STOCK_CHECK';
                  const showingCandidates = reassignPkgId === pkg.id;
                  const canAssignRider =
                    !deliveriesQuery.isError &&
                    ['STOCK_RESERVED', 'PREPARING', 'READY_FOR_PICKUP', 'FAILED', 'RETURNED'].includes(
                      pkg.status
                    ) &&
                    (!pkgDel?.delivery_partner_id || pkgDel?.status === 'FAILED');
                  const showingDrivers = assigningPkgId === pkg.id;
                  const allApprovedDrivers = driversQuery.data ?? [];
                  const onlineDrivers = allApprovedDrivers.filter(
                    (d) => d.availability_status === 'ONLINE'
                  );

                  return (
                    <GlassCard key={pkg.id} style={styles.card}>
                      <View style={styles.rowBetween}>
                        <View style={styles.sourceRow}>
                          {pkg.source_type === 'HUB' ? (
                            <Warehouse size={18} color={palette.accentPrimary} />
                          ) : (
                            <Building2 size={18} color={palette.statusInfo} />
                          )}
                          <Text style={[styles.pkgTitle, { color: palette.textPrimary }]}>
                            {pkg.package_code} · {pkg.source_type}
                          </Text>
                        </View>
                        <StatusPill
                          label={humanizeStatus(pkg.status)}
                          tone={getStatusTone(pkg.status)}
                        />
                      </View>

                      <Text style={[styles.meta, { color: palette.textSecondary }]}>
                        Source: {pkg.partner_pharmacy_name ?? pkg.location_name} · Subtotal{' '}
                        {formatINR(pkg.package_subtotal)}
                      </Text>

                      {pkg.failure_reason ? (
                        <Text style={[styles.meta, { color: palette.statusDanger }]}>
                          {pkg.failure_reason}
                        </Text>
                      ) : null}

                      {pkg.items.map((it) => (
                        <View key={it.id} style={styles.pkgItemRow}>
                          <Package size={14} color={palette.textMuted} />
                          <Text style={[styles.pkgItemText, { color: palette.textPrimary }]}>
                            {it.medicine_name} ({it.strength}) × {it.quantity}
                          </Text>
                          <Text style={[styles.meta, { color: palette.textSecondary }]}>
                            {formatINR(it.unit_price)}
                          </Text>
                        </View>
                      ))}

                      {latestReq ? (
                        <Text style={[styles.meta, { color: palette.textMuted, marginTop: 6 }]}>
                          Sourcing {latestReq.request_code}: {humanizeStatus(latestReq.status)}
                          {latestReq.partner_remarks ? ` (${latestReq.partner_remarks})` : ''}
                        </Text>
                      ) : null}

                      {pkg.source_type === 'HUB' &&
                      (pkg.status === 'STOCK_RESERVED' || pkg.status === 'PREPARING') ? (
                        <View style={styles.actionRow}>
                          {pkg.status === 'STOCK_RESERVED' ? (
                            <PrimaryButton
                              title="Mark Preparing"
                              variant="secondary"
                              size="sm"
                              style={{ flex: 1 }}
                              loading={hubAdvanceMutation.isPending}
                              onPress={() =>
                                hubAdvanceMutation.mutate({
                                  fulfilmentId: pkg.id,
                                  targetStatus: 'PREPARING',
                                })
                              }
                            />
                          ) : null}
                          <PrimaryButton
                            title="Ready for Pickup"
                            size="sm"
                            style={{ flex: 1 }}
                            loading={hubAdvanceMutation.isPending}
                            onPress={() =>
                              hubAdvanceMutation.mutate({
                                fulfilmentId: pkg.id,
                                targetStatus: 'READY_FOR_PICKUP',
                              })
                            }
                          />
                        </View>
                      ) : null}

                      {pkgDel && pkgDel.delivery_partner_id ? (
                        <View
                          style={[
                            styles.alertBox,
                            {
                              backgroundColor: palette.surfaceGlass,
                              borderColor: palette.borderStrong,
                            },
                          ]}
                        >
                          <Bike size={16} color={palette.accentPrimary} />
                          <View style={{ flex: 1 }}>
                            <Text
                              style={{
                                ...TYPOGRAPHY.caption,
                                fontWeight: '700',
                                color: palette.textPrimary,
                              }}
                            >
                              {pkgDel.delivery_code} · {humanizeStatus(pkgDel.status)}
                            </Text>
                            <Text style={{ ...TYPOGRAPHY.caption, color: palette.textSecondary }}>
                              Rider: {pkgDel.driver_name ?? 'Assigned'} (
                              {pkgDel.driver_vehicle ?? 'Vehicle'})
                              {pkgDel.pod_verified ? ' · POD Verified' : ''}
                            </Text>
                            {pkgDel.events.length > 0 ? (
                              <Text style={{ ...TYPOGRAPHY.micro, color: palette.textMuted, marginTop: 2 }}>
                                Latest: {humanizeStatus(pkgDel.events[pkgDel.events.length - 1].event_type)}{' '}
                                · {formatDateTime(pkgDel.events[pkgDel.events.length - 1].created_at)}
                              </Text>
                            ) : null}
                          </View>
                        </View>
                      ) : null}

                      {canAssignRider ? (
                        <View style={{ marginTop: SPACING.sm, gap: SPACING.sm }}>
                          <PrimaryButton
                            title={
                              showingDrivers
                                ? 'Close Rider Dispatch'
                                : pkgDel?.status === 'FAILED'
                                  ? 'Re-assign Delivery Partner'
                                  : 'Assign Delivery Partner'
                            }
                            variant="secondary"
                            onPress={() =>
                              setAssigningPkgId(showingDrivers ? null : pkg.id)
                            }
                          />
                          {showingDrivers ? (
                            driversQuery.isLoading ? (
                              <SkeletonBox height={48} />
                            ) : driversQuery.isError ? (
                              <ErrorStateView
                                message="Unable to load approved riders."
                                onRetry={() => void driversQuery.refetch()}
                              />
                            ) : onlineDrivers.length === 0 ? (
                              <Text style={[styles.meta, { color: palette.statusWarning }]}>
                                No approved ONLINE riders right now ({allApprovedDrivers.length}{' '}
                                approved total). Have a Delivery Partner toggle ONLINE in the app.
                              </Text>
                            ) : (
                              onlineDrivers.map((drv) => (
                                <View
                                  key={drv.id}
                                  style={[
                                    styles.candRow,
                                    {
                                      backgroundColor: palette.surfaceGlass,
                                      borderColor: palette.borderSubtle,
                                    },
                                  ]}
                                >
                                  <View style={{ flex: 1 }}>
                                    <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                                      {drv.full_name ?? drv.vehicle_registration}
                                    </Text>
                                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                                      {drv.vehicle_type} · {drv.vehicle_registration} ·{' '}
                                      {drv.availability_status}
                                    </Text>
                                  </View>
                                  <PrimaryButton
                                    title="Dispatch"
                                    size="sm"
                                    loading={assignRiderMutation.isPending}
                                    onPress={() =>
                                      assignRiderMutation.mutate({
                                        fulfilmentId: pkg.id,
                                        driverId: drv.id,
                                      })
                                    }
                                  />
                                </View>
                              ))
                            )
                          ) : null}
                        </View>
                      ) : null}

                      {needsReassign ? (
                        <View style={{ marginTop: SPACING.sm, gap: SPACING.sm }}>
                          <PrimaryButton
                            title={
                              showingCandidates
                                ? 'Hide Alternate Partners'
                                : 'Select Alternate Partner'
                            }
                            variant="destructive"
                            size="sm"
                            onPress={() =>
                              setReassignPkgId(showingCandidates ? null : pkg.id)
                            }
                          />
                          {showingCandidates ? (
                            candidatesQuery.isLoading ? (
                              <SkeletonBox height={50} />
                            ) : (candidatesQuery.data?.length ?? 0) === 0 ? (
                              <Text style={[styles.meta, { color: palette.statusDanger }]}>
                                No verified OPEN partners currently hold all required items.
                              </Text>
                            ) : (
                              candidatesQuery.data?.map((cand) => (
                                <View
                                  key={cand.partner_pharmacy_id}
                                  style={[
                                    styles.candRow,
                                    {
                                      backgroundColor: palette.surfaceGlass,
                                      borderColor: palette.borderSubtle,
                                    },
                                  ]}
                                >
                                  <View style={{ flex: 1 }}>
                                    <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                                      {cand.pharmacy_name}
                                    </Text>
                                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                                      Est {formatINR(cand.estimated_subtotal)}
                                      {cand.distance_km ? ` · ${cand.distance_km} km` : ''}
                                      {cand.already_rejected_for_order
                                        ? ' · Previously rejected'
                                        : ''}
                                    </Text>
                                  </View>
                                  <PrimaryButton
                                    title="Assign"
                                    size="sm"
                                    loading={reassignMutation.isPending}
                                    onPress={() =>
                                      reassignMutation.mutate({
                                        fulfilmentId: pkg.id,
                                        partnerId: cand.partner_pharmacy_id,
                                      })
                                    }
                                  />
                                </View>
                              ))
                            )
                          ) : null}
                        </View>
                      ) : null}
                    </GlassCard>
                  );
                })}
              </View>
            ) : null}

            {canCancel ? (
              <PrimaryButton
                title="Cancel Order (Admin Override)"
                variant="danger"
                onPress={() => setConfirmCancelOrder(true)}
              />
            ) : null}
          </>
        )}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(decisionModal)}
        title={
          decisionModal === 'APPROVED'
            ? `Approve order #${order?.order_number ?? ''}?`
            : `Reject order #${order?.order_number ?? ''}?`
        }
        description={
          decisionModal === 'APPROVED'
            ? 'Approve this order for hub/partner stock allocation.'
            : 'Provide a clear reason. Any captured payment will enter refund queue.'
        }
        confirmLabel={decisionModal === 'APPROVED' ? 'Approve Order' : 'Reject Order'}
        variant={decisionModal === 'APPROVED' ? 'primary' : 'danger'}
        requireTextInput={decisionModal === 'REJECTED'}
        inputLabel="Pharmacist Remarks"
        inputPlaceholder="e.g. Invalid prescription / clinically contraindicated"
        minInputLength={3}
        loading={reviewOrderMutation.isPending}
        onCancel={() => setDecisionModal(null)}
        onConfirm={(remarks) => {
          if (!decisionModal) return;
          reviewOrderMutation.mutate({
            decision: decisionModal,
            remarks: remarks || 'Reviewed by pharmacist',
          });
        }}
      />

      <ConfirmModal
        visible={confirmCancelOrder}
        title={`Cancel order #${order?.order_number ?? ''}?`}
        description="Un-dispatched Hub & Partner reservations will release and eligible online payments will queue for refund."
        confirmLabel="Confirm Cancellation"
        variant="danger"
        requireTextInput
        inputLabel="Operational Reason"
        inputPlaceholder="e.g. Customer requested cancel / unfulfillable stock"
        minInputLength={3}
        loading={cancelMutation.isPending}
        onCancel={() => setConfirmCancelOrder(false)}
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
  card: { marginBottom: SPACING.md },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  title: { ...TYPOGRAPHY.h1, flex: 1 },
  sectionTitle: { ...TYPOGRAPHY.h2, marginBottom: SPACING.sm },
  subTitle: { ...TYPOGRAPHY.caption, fontWeight: '700', marginBottom: 6 },
  meta: { ...TYPOGRAPHY.caption, marginTop: 2 },
  alertBox: {
    marginTop: SPACING.sm,
    borderWidth: 1,
    borderRadius: RADII.md,
    padding: SPACING.sm,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  lineBox: {
    paddingVertical: 8,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: 'rgba(148,163,184,0.2)',
  },
  overrideChips: { gap: SPACING.xs, marginTop: 6 },
  lineCandChip: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  itemName: { ...TYPOGRAPHY.bodyMedium, fontWeight: '600', flex: 1 },
  candRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    borderWidth: 1,
    borderRadius: RADII.md,
    padding: SPACING.sm,
    marginBottom: 6,
  },
  sourceRow: { flexDirection: 'row', alignItems: 'center', gap: 6, flex: 1 },
  pkgTitle: { ...TYPOGRAPHY.title },
  pkgItemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 6,
  },
  pkgItemText: { ...TYPOGRAPHY.caption, flex: 1 },
  actionRow: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.md },
});
