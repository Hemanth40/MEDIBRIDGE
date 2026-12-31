import React, { useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Inbox } from 'lucide-react-native';
import { partnerApi } from '../../../api/partnerApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { ProcurementRequest } from '../../../types/partner';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../../utils/format';

interface AcceptLineDraft {
  procurement_item_id: string;
  medicine_name: string;
  strength: string;
  requested_qty: number;
  confirmed_qty: string;
  confirmed_unit_price: string;
}

export default function PartnerRequestsTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [acceptingReq, setAcceptingReq] = useState<ProcurementRequest | null>(null);
  const [acceptLines, setAcceptLines] = useState<AcceptLineDraft[]>([]);
  const [rejectingReq, setRejectingReq] = useState<ProcurementRequest | null>(null);
  const [handoverReq, setHandoverReq] = useState<ProcurementRequest | null>(null);

  const reqQuery = useQuery({
    queryKey: ['partner', 'requests'],
    queryFn: () => partnerApi.listRequests(),
  });
  const invQuery = useQuery({
    queryKey: ['partner', 'inventory'],
    queryFn: partnerApi.listInventory,
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['partner', 'requests'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'movements'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'settlements'] }),
    ]);
  };

  const priceLookupByMed = useMemo(() => {
    const map = new Map<string, string>();
    for (const inv of invQuery.data ?? []) {
      if (inv.is_available && !inv.is_recalled && !inv.is_expired && !map.has(inv.medicine_id)) {
        map.set(inv.medicine_id, inv.partner_price);
      }
    }
    return map;
  }, [invQuery.data]);

  const acceptMutation = useMutation({
    mutationFn: ({
      reqId,
      lines,
    }: {
      reqId: string;
      lines: AcceptLineDraft[];
    }) =>
      partnerApi.acceptRequest(reqId, {
        items: lines.map((l) => ({
          procurement_item_id: l.procurement_item_id,
          confirmed_qty: Number.parseInt(l.confirmed_qty, 10) || l.requested_qty,
          confirmed_unit_price: l.confirmed_unit_price.trim(),
        })),
      }),
    onSuccess: async (updated) => {
      await invalidateAll();
      setAcceptingReq(null);
      showSuccess(`Accepted ${updated.request_code} & reserved partner stock.`);
    },
    onError: (err) => showError(err, 'Unable to accept sourcing request.'),
  });

  const rejectMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      partnerApi.rejectRequest(id, reason),
    onSuccess: async (updated) => {
      await invalidateAll();
      setRejectingReq(null);
      showSuccess(`Rejected ${updated.request_code}; Admin alerted to reassign.`);
    },
    onError: (err) => showError(err, 'Unable to reject sourcing request.'),
  });

  const transitionMutation = useMutation({
    mutationFn: ({
      id,
      action,
    }: {
      id: string;
      action: 'preparing' | 'ready' | 'handover';
    }) => {
      if (action === 'preparing') return partnerApi.markPreparing(id);
      if (action === 'ready') return partnerApi.markReadyForPickup(id);
      return partnerApi.confirmHandover(id);
    },
    onSuccess: async (updated, vars) => {
      await invalidateAll();
      setHandoverReq(null);
      showSuccess(
        vars.action === 'handover'
          ? `Handover recorded for ${updated.request_code}.`
          : `${updated.request_code} updated to ${humanizeStatus(updated.fulfilment_status)}.`
      );
    },
    onError: (err) => showError(err, 'Workflow update failed.'),
  });

  const openAcceptModal = (req: ProcurementRequest) => {
    setAcceptingReq(req);
    setAcceptLines(
      req.items.map((it) => ({
        procurement_item_id: it.id,
        medicine_name: it.medicine_name,
        strength: it.strength,
        requested_qty: it.requested_qty,
        confirmed_qty: String(it.requested_qty),
        confirmed_unit_price:
          it.confirmed_unit_price ??
          priceLookupByMed.get(it.medicine_id) ??
          '',
      }))
    );
  };

  const activeRequests =
    reqQuery.data?.filter((r) =>
      ['SENT_TO_PARTNER', 'ACCEPTED', 'STOCK_RESERVED', 'READY_FOR_PICKUP'].includes(
        r.status
      )
    ) ?? [];

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={reqQuery.isRefetching}
        onRefresh={() => void invalidateAll()}
      >
        <ScreenHeader
          title="Sourcing Requests"
          subtitle="Confirm stock & unit pricing, prepare package & hand over directly to rider"
          showBell
        />

        {reqQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={20} width="55%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="85%" />
          </GlassCard>
        ) : reqQuery.isError ? (
          <ErrorStateView
            message="Could not fetch sourcing requests."
            onRetry={() => void reqQuery.refetch()}
          />
        ) : activeRequests.length === 0 ? (
          <EmptyStateView
            icon={<Inbox size={24} color={palette.accentPrimary} />}
            title="No active sourcing requests"
            description="Incoming sourcing requests from the Central Hub appear here."
          />
        ) : (
          activeRequests.map((req) => (
            <GlassCard key={req.id} elevated style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.reqCode, { color: palette.textPrimary }]}>
                  {req.request_code}
                </Text>
                <StatusPill
                  label={humanizeStatus(req.fulfilment_status)}
                  tone={getStatusTone(req.fulfilment_status)}
                />
              </View>
              <Text style={[styles.subMeta, { color: palette.textMuted }]}>
                Request Status: {humanizeStatus(req.status)} · Expires{' '}
                {formatDateTime(req.expires_at)}
              </Text>

              {req.items.map((item) => (
                <Text key={item.id} style={[styles.meta, { color: palette.textPrimary }]}>
                  • {item.medicine_name} ({item.strength}) ×{' '}
                  {item.confirmed_qty ?? item.requested_qty}
                  {item.confirmed_unit_price
                    ? ` @ ${formatINR(item.confirmed_unit_price)}`
                    : priceLookupByMed.get(item.medicine_id)
                      ? ` (Store price ${formatINR(priceLookupByMed.get(item.medicine_id))})`
                      : ''}
                </Text>
              ))}

              {req.events.length > 0 ? (
                <Text style={[styles.subMeta, { color: palette.textMuted, marginTop: 6 }]}>
                  Latest event: {humanizeStatus(req.events[req.events.length - 1].event_type)} ·{' '}
                  {formatDateTime(req.events[req.events.length - 1].created_at)}
                </Text>
              ) : null}

              {req.status === 'SENT_TO_PARTNER' ? (
                <View
                  style={[
                    styles.cardFooter,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  <PrimaryButton
                    title="Reject"
                    variant="destructive"
                    size="sm"
                    onPress={() => setRejectingReq(req)}
                  />
                  <PrimaryButton
                    title="Review & Accept"
                    variant="primary"
                    size="sm"
                    onPress={() => openAcceptModal(req)}
                  />
                </View>
              ) : null}

              {req.status === 'STOCK_RESERVED' &&
              req.fulfilment_status === 'STOCK_RESERVED' ? (
                <View
                  style={[
                    styles.cardFooter,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  <PrimaryButton
                    title="Start Preparing"
                    size="sm"
                    loading={transitionMutation.isPending}
                    onPress={() =>
                      transitionMutation.mutate({
                        id: req.id,
                        action: 'preparing',
                      })
                    }
                  />
                </View>
              ) : null}

              {req.status === 'STOCK_RESERVED' &&
              req.fulfilment_status === 'PREPARING' ? (
                <View
                  style={[
                    styles.cardFooter,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  <PrimaryButton
                    title="Mark Ready for Pickup"
                    size="sm"
                    loading={transitionMutation.isPending}
                    onPress={() =>
                      transitionMutation.mutate({
                        id: req.id,
                        action: 'ready',
                      })
                    }
                  />
                </View>
              ) : null}

              {req.status === 'READY_FOR_PICKUP' ? (
                <View
                  style={[
                    styles.cardFooterCol,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  {!req.has_authorized_delivery ? (
                    <View
                      style={[
                        styles.guardBox,
                        { backgroundColor: palette.statusWarningSoft },
                      ]}
                    >
                      <AlertTriangle size={15} color={palette.statusWarning} />
                      <Text
                        style={{
                          ...TYPOGRAPHY.caption,
                          color: palette.statusWarning,
                          flex: 1,
                        }}
                      >
                        Awaiting authorized delivery partner assignment before physical handover.
                      </Text>
                    </View>
                  ) : null}
                  <View style={{ flexDirection: 'row', justifyContent: 'flex-end' }}>
                    <PrimaryButton
                      title="Confirm Handover"
                      size="sm"
                      disabled={!req.has_authorized_delivery}
                      loading={transitionMutation.isPending}
                      onPress={() => setHandoverReq(req)}
                    />
                  </View>
                </View>
              ) : null}
            </GlassCard>
          ))
        )}
      </KeyboardScrollView>

      <Modal
        visible={Boolean(acceptingReq)}
        transparent
        animationType="fade"
        onRequestClose={() => setAcceptingReq(null)}
      >
        <Pressable
          style={styles.backdrop}
          onPress={() => (!acceptMutation.isPending ? setAcceptingReq(null) : undefined)}
        >
          <Pressable style={styles.sheet} onPress={() => {}}>
            <GlassCard elevated blurred style={{ maxHeight: 540 }}>
              <ScrollView keyboardShouldPersistTaps="handled">
                <Text style={[styles.modalTitle, { color: palette.textPrimary }]}>
                  Confirm Stock & Pricing · {acceptingReq?.request_code}
                </Text>
                <Text style={[styles.subMeta, { color: palette.textSecondary, marginBottom: SPACING.md }]}>
                  Verify exact dispense quantities and partner unit prices before locking inventory reservation.
                </Text>

                {acceptLines.map((line, idx) => (
                  <View key={line.procurement_item_id} style={styles.lineCard}>
                    <Text style={[styles.lineTitle, { color: palette.textPrimary }]}>
                      {line.medicine_name} ({line.strength}) · Requested {line.requested_qty}
                    </Text>
                    <View style={styles.twoCol}>
                      <View style={{ flex: 1 }}>
                        <FormInput
                          label="Confirmed Qty"
                          keyboardType="numeric"
                          value={line.confirmed_qty}
                          onChangeText={(txt) =>
                            setAcceptLines((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, confirmed_qty: txt } : p
                              )
                            )
                          }
                        />
                      </View>
                      <View style={{ flex: 1 }}>
                        <FormInput
                          label="Unit Price (₹)"
                          keyboardType="numeric"
                          placeholder="0.00"
                          value={line.confirmed_unit_price}
                          onChangeText={(txt) =>
                            setAcceptLines((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, confirmed_unit_price: txt } : p
                              )
                            )
                          }
                        />
                      </View>
                    </View>
                  </View>
                ))}

                <View style={styles.btnRow}>
                  <PrimaryButton
                    title="Cancel"
                    variant="secondary"
                    size="md"
                    disabled={acceptMutation.isPending}
                    onPress={() => setAcceptingReq(null)}
                    style={{ flex: 1 }}
                  />
                  <PrimaryButton
                    title="Accept & Reserve"
                    size="md"
                    loading={acceptMutation.isPending}
                    onPress={() => {
                      if (!acceptingReq) return;
                      for (const line of acceptLines) {
                        const q = Number.parseInt(line.confirmed_qty, 10);
                        const p = Number.parseFloat(line.confirmed_unit_price);
                        if (Number.isNaN(q) || q <= 0 || Number.isNaN(p) || p <= 0) {
                          showError(
                            new Error(
                              `Enter valid positive quantity and unit price for ${line.medicine_name}.`
                            )
                          );
                          return;
                        }
                      }
                      acceptMutation.mutate({
                        reqId: acceptingReq.id,
                        lines: acceptLines,
                      });
                    }}
                    style={{ flex: 1 }}
                  />
                </View>
              </ScrollView>
            </GlassCard>
          </Pressable>
        </Pressable>
      </Modal>

      <ConfirmModal
        visible={Boolean(rejectingReq)}
        title={`Reject request ${rejectingReq?.request_code ?? ''}?`}
        description="Stock will NOT be reserved and the Central Administrator will immediately route the package to another pharmacy."
        confirmLabel="Reject Request"
        variant="danger"
        requireTextInput
        inputLabel="Rejection Reason"
        inputPlaceholder="e.g. Stock damaged / expired lot / closing soon"
        minInputLength={3}
        loading={rejectMutation.isPending}
        onCancel={() => setRejectingReq(null)}
        onConfirm={(reason) => {
          if (!rejectingReq) return;
          rejectMutation.mutate({ id: rejectingReq.id, reason });
        }}
      />

      <ConfirmModal
        visible={Boolean(handoverReq)}
        title={`Confirm physical handover (${handoverReq?.request_code ?? ''})?`}
        description="Verify you checked the assigned MediBridge rider details and handed over the sealed package directly for customer delivery."
        confirmLabel="Confirm Handover"
        variant="primary"
        loading={transitionMutation.isPending}
        onCancel={() => setHandoverReq(null)}
        onConfirm={() => {
          if (!handoverReq) return;
          transitionMutation.mutate({ id: handoverReq.id, action: 'handover' });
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
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  reqCode: { ...TYPOGRAPHY.title },
  subMeta: { ...TYPOGRAPHY.micro, marginBottom: 4 },
  meta: { ...TYPOGRAPHY.body, marginTop: 2 },
  btnRow: { flexDirection: 'row', gap: SPACING.sm, marginTop: SPACING.md },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  cardFooterCol: {
    gap: SPACING.sm,
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  guardBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    padding: SPACING.sm,
    borderRadius: 10,
  },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(2, 10, 8, 0.72)',
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  sheet: { width: '100%' },
  modalTitle: { ...TYPOGRAPHY.h2, marginBottom: 4 },
  lineCard: { marginBottom: SPACING.sm },
  lineTitle: { ...TYPOGRAPHY.bodyMedium, fontWeight: '600', marginBottom: 6 },
  twoCol: { flexDirection: 'row', gap: SPACING.sm },
});
