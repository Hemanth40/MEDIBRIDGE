import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bike, Building2, Mail, MapPin, Phone, Search, Users } from 'lucide-react-native';
import { adminApi } from '../../../api/adminApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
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
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, getStatusTone, humanizeStatus } from '../../../utils/format';

type DirectoryTab = 'PHARMACIES' | 'RIDERS' | 'CUSTOMERS';
type DecisionType = 'APPROVED' | 'SUSPENDED' | 'REJECTED';

export default function AdminPeopleDirectoryTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [entityTab, setEntityTab] = useState<DirectoryTab>('PHARMACIES');
  const [searchQuery, setSearchQuery] = useState('');
  const [filterStatus, setFilterStatus] = useState<
    'ALL' | 'PENDING' | 'APPROVED' | 'SUSPENDED' | 'REJECTED'
  >('ALL');
  const [modalAction, setModalAction] = useState<
    | {
        kind: 'PARTNER' | 'DRIVER';
        id: string;
        name: string;
        decision: DecisionType;
      }
    | {
        kind: 'CUSTOMER';
        id: string;
        name: string;
        nextActive: boolean;
      }
    | null
  >(null);

  const partnersQuery = useQuery({
    queryKey: ['admin', 'partners'],
    queryFn: () => adminApi.listPartners(),
  });
  const driversQuery = useQuery({
    queryKey: ['admin', 'delivery-partners'],
    queryFn: () => adminApi.listDeliveryPartners(),
  });
  const customersQuery = useQuery({
    queryKey: ['admin', 'customers'],
    queryFn: () => adminApi.listCustomers(),
  });

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'partners'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'delivery-partners'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'customers'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit-logs'] }),
    ]);
  };

  const partnerMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: DecisionType;
      reason?: string;
    }) => adminApi.verifyPartner(id, { decision, reason }),
    onSuccess: async (_res, vars) => {
      await invalidate();
      setModalAction(null);
      showSuccess(`Partner pharmacy ${vars.decision.toLowerCase()}.`);
    },
    onError: (err) => showError(err, 'Could not update partner status.'),
  });

  const driverMutation = useMutation({
    mutationFn: ({
      id,
      decision,
    }: {
      id: string;
      decision: DecisionType;
    }) => adminApi.verifyDeliveryPartner(id, decision),
    onSuccess: async (_res, vars) => {
      await invalidate();
      setModalAction(null);
      showSuccess(`Delivery partner ${vars.decision.toLowerCase()}.`);
    },
    onError: (err) => showError(err, 'Could not update delivery partner status.'),
  });

  const customerStatusMutation = useMutation({
    mutationFn: ({
      id,
      isActive,
      reason,
    }: {
      id: string;
      isActive: boolean;
      reason?: string;
    }) => adminApi.updateCustomerStatus(id, { is_active: isActive, reason }),
    onSuccess: async (updated) => {
      await invalidate();
      setModalAction(null);
      showSuccess(
        `${updated.full_name} account ${updated.is_active ? 'activated' : 'deactivated'}.`
      );
    },
    onError: (err) => showError(err, 'Could not update customer status.'),
  });

  const q = searchQuery.trim().toLowerCase();

  const partners = useMemo(() => {
    const list = partnersQuery.data ?? [];
    return list.filter((p) => {
      const statusMatch =
        filterStatus === 'ALL' || p.verification_status === filterStatus;
      const textMatch =
        !q ||
        p.pharmacy_name.toLowerCase().includes(q) ||
        p.drug_license_number.toLowerCase().includes(q) ||
        p.city.toLowerCase().includes(q) ||
        p.address_line1.toLowerCase().includes(q);
      return statusMatch && textMatch;
    });
  }, [partnersQuery.data, filterStatus, q]);

  const drivers = useMemo(() => {
    const list = driversQuery.data ?? [];
    return list.filter((d) => {
      const statusMatch =
        filterStatus === 'ALL' || d.verification_status === filterStatus;
      const textMatch =
        !q ||
        (d.full_name ?? '').toLowerCase().includes(q) ||
        d.vehicle_registration.toLowerCase().includes(q) ||
        d.driving_license_number.toLowerCase().includes(q);
      return statusMatch && textMatch;
    });
  }, [driversQuery.data, filterStatus, q]);

  const customers = useMemo(() => {
    const list = customersQuery.data ?? [];
    return list.filter((c) => {
      const statusMatch =
        filterStatus === 'ALL' ||
        (filterStatus === 'APPROVED' ? c.is_active : !c.is_active);
      const textMatch =
        !q ||
        c.full_name.toLowerCase().includes(q) ||
        c.email.toLowerCase().includes(q) ||
        c.phone.toLowerCase().includes(q) ||
        (c.default_city ?? '').toLowerCase().includes(q);
      return statusMatch && textMatch;
    });
  }, [customersQuery.data, filterStatus, q]);

  const filterChips =
    entityTab === 'CUSTOMERS'
      ? ([
          { key: 'ALL', label: `All (${customersQuery.data?.length ?? 0})` },
          { key: 'APPROVED', label: 'Active' },
          { key: 'PENDING', label: 'Inactive' },
        ] as const)
      : ([
          { key: 'ALL', label: 'All' },
          { key: 'PENDING', label: 'Pending' },
          { key: 'APPROVED', label: 'Approved' },
          { key: 'SUSPENDED', label: 'Suspended' },
          { key: 'REJECTED', label: 'Rejected' },
        ] as const);

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={
          partnersQuery.isRefetching ||
          driversQuery.isRefetching ||
          customersQuery.isRefetching
        }
        onRefresh={() => void invalidate()}
      >
        <ScreenHeader
          eyebrow="Network Directory"
          title="People & Partners"
          subtitle="Manage partner pharmacies, delivery riders & customers separately"
          showBell
        />

        <View style={{ marginBottom: SPACING.md }}>
          <SegmentedControl
            value={entityTab}
            onChange={(next) => {
              setEntityTab(next);
              setFilterStatus('ALL');
            }}
            options={[
              {
                key: 'PHARMACIES',
                label: 'Pharmacies',
                badge: partnersQuery.data?.length ?? 0,
              },
              {
                key: 'RIDERS',
                label: 'Riders',
                badge: driversQuery.data?.length ?? 0,
              },
              {
                key: 'CUSTOMERS',
                label: 'Customers',
                badge: customersQuery.data?.length ?? 0,
              },
            ]}
          />
        </View>

        <View
          style={[
            styles.searchWrap,
            { backgroundColor: palette.surfaceGlass, borderColor: palette.borderSubtle },
          ]}
        >
          <Search size={18} color={palette.textMuted} />
          <TextInput
            value={searchQuery}
            onChangeText={setSearchQuery}
            placeholder={
              entityTab === 'PHARMACIES'
                ? 'Search pharmacy, license, or city...'
                : entityTab === 'RIDERS'
                  ? 'Search rider name, DL, or plate...'
                  : 'Search customer name, email, or city...'
            }
            placeholderTextColor={palette.textMuted}
            style={[styles.searchInput, { color: palette.textPrimary }]}
          />
        </View>

        <View style={styles.filterRow}>
          {filterChips.map((chip) => {
            const active = filterStatus === chip.key;
            return (
              <Pressable
                key={chip.key}
                onPress={() => setFilterStatus(chip.key)}
                style={[
                  styles.filterChip,
                  {
                    backgroundColor: active
                      ? palette.accentPrimary
                      : palette.surfaceGlass,
                  },
                ]}
              >
                <Text
                  style={{
                    ...TYPOGRAPHY.caption,
                    fontWeight: '600',
                    color: active ? palette.accentPrimaryText : palette.textSecondary,
                  }}
                >
                  {chip.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Partner Pharmacies Panel */}
        {entityTab === 'PHARMACIES' ? (
          partnersQuery.isLoading ? (
            <GlassCard style={styles.card}>
              <SkeletonBox height={20} width="65%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={14} width="80%" />
            </GlassCard>
          ) : partnersQuery.isError ? (
            <ErrorStateView
              message="Failed to fetch partner pharmacies."
              onRetry={() => void partnersQuery.refetch()}
            />
          ) : partners.length === 0 ? (
            <EmptyStateView
              icon={<Building2 size={24} color={palette.accentPrimary} />}
              title="No partner pharmacies match"
              description="Registered partner stores appear here for license verification."
            />
          ) : (
            partners.map((partner) => (
              <GlassCard key={partner.id} style={styles.card}>
                <View style={styles.cardHeader}>
                  <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                    <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                      {partner.pharmacy_name}
                    </Text>
                    <Text style={[styles.subText, { color: palette.textSecondary }]}>
                      {partner.legal_entity_name}
                    </Text>
                  </View>
                  <StatusPill
                    label={humanizeStatus(partner.verification_status)}
                    tone={getStatusTone(partner.verification_status)}
                  />
                </View>

                <View style={styles.metaStack}>
                  <View style={styles.iconLine}>
                    <MapPin size={14} color={palette.textMuted} />
                    <Text style={[styles.metaText, { color: palette.textSecondary }]}>
                      {partner.address_line1}, {partner.city} {partner.postal_code}
                    </Text>
                  </View>
                  <View style={styles.iconLine}>
                    <Phone size={14} color={palette.textMuted} />
                    <Text style={[styles.metaText, { color: palette.textSecondary }]}>
                      {partner.contact_phone} · License {partner.drug_license_number}
                    </Text>
                  </View>
                  <View style={styles.iconLine}>
                    <View
                      style={[
                        styles.statusDot,
                        {
                          backgroundColor:
                            partner.operating_status === 'OPEN'
                              ? palette.statusSuccess
                              : palette.statusWarning,
                        },
                      ]}
                    />
                    <Text style={[styles.metaText, { color: palette.textMuted }]}>
                      Store status: {partner.operating_status}
                      {partner.gst_number ? ` · GST ${partner.gst_number}` : ''}
                    </Text>
                  </View>
                </View>

                {partner.rejection_reason ? (
                  <Text style={[styles.reasonText, { color: palette.statusDanger }]}>
                    Note: {partner.rejection_reason}
                  </Text>
                ) : null}

                <View style={[styles.actionRow, { borderTopColor: palette.divider }]}>
                  {partner.verification_status === 'PENDING' ? (
                    <PrimaryButton
                      title="Reject"
                      variant="destructive"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'PARTNER',
                          id: partner.id,
                          name: partner.pharmacy_name,
                          decision: 'REJECTED',
                        })
                      }
                    />
                  ) : null}
                  {partner.verification_status === 'APPROVED' ? (
                    <PrimaryButton
                      title="Suspend"
                      variant="destructive"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'PARTNER',
                          id: partner.id,
                          name: partner.pharmacy_name,
                          decision: 'SUSPENDED',
                        })
                      }
                    />
                  ) : null}
                  {partner.verification_status !== 'APPROVED' ? (
                    <PrimaryButton
                      title="Approve Store"
                      variant="primary"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'PARTNER',
                          id: partner.id,
                          name: partner.pharmacy_name,
                          decision: 'APPROVED',
                        })
                      }
                    />
                  ) : null}
                </View>
              </GlassCard>
            ))
          )
        ) : null}

        {/* Delivery Riders Panel */}
        {entityTab === 'RIDERS' ? (
          driversQuery.isLoading ? (
            <GlassCard style={styles.card}>
              <SkeletonBox height={20} width="65%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={14} width="80%" />
            </GlassCard>
          ) : driversQuery.isError ? (
            <ErrorStateView
              message="Failed to fetch delivery riders."
              onRetry={() => void driversQuery.refetch()}
            />
          ) : drivers.length === 0 ? (
            <EmptyStateView
              icon={<Bike size={24} color={palette.accentPrimary} />}
              title="No delivery riders match"
              description="Courier partners appear here for license and vehicle approval."
            />
          ) : (
            drivers.map((driver) => (
              <GlassCard key={driver.id} style={styles.card}>
                <View style={styles.cardHeader}>
                  <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                    <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                      {driver.full_name ?? driver.vehicle_registration}
                    </Text>
                    <Text style={[styles.subText, { color: palette.textSecondary }]}>
                      {driver.vehicle_type} · {driver.vehicle_registration}
                    </Text>
                  </View>
                  <StatusPill
                    label={humanizeStatus(driver.verification_status)}
                    tone={getStatusTone(driver.verification_status)}
                  />
                </View>

                <View style={styles.metaStack}>
                  <View style={styles.iconLine}>
                    <Phone size={14} color={palette.textMuted} />
                    <Text style={[styles.metaText, { color: palette.textSecondary }]}>
                      {driver.phone ?? 'No phone'} · DL {driver.driving_license_number}
                    </Text>
                  </View>
                  <View style={styles.iconLine}>
                    <View
                      style={[
                        styles.statusDot,
                        {
                          backgroundColor:
                            driver.availability_status === 'ONLINE'
                              ? palette.statusSuccess
                              : palette.textMuted,
                        },
                      ]}
                    />
                    <Text style={[styles.metaText, { color: palette.textMuted }]}>
                      {driver.availability_status} · Joined{' '}
                      {formatDateTime(driver.created_at)}
                    </Text>
                  </View>
                </View>

                <View style={[styles.actionRow, { borderTopColor: palette.divider }]}>
                  {driver.verification_status === 'PENDING' ? (
                    <PrimaryButton
                      title="Reject"
                      variant="destructive"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'DRIVER',
                          id: driver.id,
                          name: driver.full_name ?? driver.vehicle_registration,
                          decision: 'REJECTED',
                        })
                      }
                    />
                  ) : null}
                  {driver.verification_status === 'APPROVED' ? (
                    <PrimaryButton
                      title="Suspend Rider"
                      variant="destructive"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'DRIVER',
                          id: driver.id,
                          name: driver.full_name ?? driver.vehicle_registration,
                          decision: 'SUSPENDED',
                        })
                      }
                    />
                  ) : null}
                  {driver.verification_status !== 'APPROVED' ? (
                    <PrimaryButton
                      title="Approve Rider"
                      variant="primary"
                      size="sm"
                      onPress={() =>
                        setModalAction({
                          kind: 'DRIVER',
                          id: driver.id,
                          name: driver.full_name ?? driver.vehicle_registration,
                          decision: 'APPROVED',
                        })
                      }
                    />
                  ) : null}
                </View>
              </GlassCard>
            ))
          )
        ) : null}

        {/* Customers Panel */}
        {entityTab === 'CUSTOMERS' ? (
          customersQuery.isLoading ? (
            <GlassCard style={styles.card}>
              <SkeletonBox height={20} width="65%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={14} width="80%" />
            </GlassCard>
          ) : customersQuery.isError ? (
            <ErrorStateView
              message="Failed to fetch registered customers."
              onRetry={() => void customersQuery.refetch()}
            />
          ) : customers.length === 0 ? (
            <EmptyStateView
              icon={<Users size={24} color={palette.accentPrimary} />}
              title="No customer accounts match"
              description="Registered MediBridge patients and shoppers appear cleanly here."
            />
          ) : (
            customers.map((customer) => (
              <GlassCard key={customer.id} style={styles.card}>
                <View style={styles.cardHeader}>
                  <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                    <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                      {customer.full_name}
                    </Text>
                    <Text style={[styles.subText, { color: palette.textSecondary }]}>
                      {customer.order_count} order{customer.order_count === 1 ? '' : 's'} ·{' '}
                      {customer.address_count} saved address
                      {customer.address_count === 1 ? '' : 'es'}
                    </Text>
                  </View>
                  <StatusPill
                    label={customer.is_active ? 'Active' : 'Inactive'}
                    tone={customer.is_active ? 'success' : 'danger'}
                  />
                </View>

                <View style={styles.metaStack}>
                  <View style={styles.iconLine}>
                    <Mail size={14} color={palette.textMuted} />
                    <Text style={[styles.metaText, { color: palette.textSecondary }]}>
                      {customer.email}
                    </Text>
                  </View>
                  <View style={styles.iconLine}>
                    <Phone size={14} color={palette.textMuted} />
                    <Text style={[styles.metaText, { color: palette.textSecondary }]}>
                      {customer.phone}
                    </Text>
                  </View>
                  {customer.default_address_line ? (
                    <View style={styles.iconLine}>
                      <MapPin size={14} color={palette.textMuted} />
                      <Text style={[styles.metaText, { color: palette.textMuted }]}>
                        {customer.default_address_line}, {customer.default_city ?? ''}{' '}
                        {customer.default_postal_code ?? ''}
                      </Text>
                    </View>
                  ) : null}
                </View>

                <View style={[styles.actionRow, { borderTopColor: palette.divider }]}>
                  <PrimaryButton
                    title={customer.is_active ? 'Deactivate Account' : 'Reactivate Account'}
                    variant={customer.is_active ? 'destructive' : 'primary'}
                    size="sm"
                    onPress={() =>
                      setModalAction({
                        kind: 'CUSTOMER',
                        id: customer.id,
                        name: customer.full_name,
                        nextActive: !customer.is_active,
                      })
                    }
                  />
                </View>
              </GlassCard>
            ))
          )
        ) : null}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(modalAction)}
        title={
          modalAction
            ? modalAction.kind === 'CUSTOMER'
              ? `${modalAction.nextActive ? 'Reactivate' : 'Deactivate'} ${modalAction.name}?`
              : `${modalAction.decision === 'APPROVED' ? 'Approve' : modalAction.decision === 'REJECTED' ? 'Reject' : 'Suspend'} ${modalAction.name}?`
            : ''
        }
        description={
          modalAction && modalAction.kind === 'CUSTOMER'
            ? modalAction.nextActive
              ? 'Customer will regain full access to place orders and manage prescriptions.'
              : 'Customer login and new orders will be paused until reactivated.'
            : modalAction && modalAction.decision === 'APPROVED'
              ? 'This account will gain live operational permissions immediately.'
              : 'This account will be blocked from receiving new allocations or delivery assignments.'
        }
        confirmLabel={
          modalAction
            ? modalAction.kind === 'CUSTOMER'
              ? modalAction.nextActive
                ? 'Reactivate'
                : 'Deactivate'
              : humanizeStatus(modalAction.decision)
            : 'Confirm'
        }
        variant={
          modalAction && modalAction.kind === 'CUSTOMER'
            ? modalAction.nextActive
              ? 'primary'
              : 'danger'
            : modalAction && modalAction.decision === 'APPROVED'
              ? 'primary'
              : 'danger'
        }
        requireTextInput={
          Boolean(modalAction && modalAction.kind === 'PARTNER' && modalAction.decision !== 'APPROVED')
        }
        inputLabel="Verification Reason"
        inputPlaceholder="e.g. Drug license document unclear or expired"
        minInputLength={3}
        loading={
          partnerMutation.isPending ||
          driverMutation.isPending ||
          customerStatusMutation.isPending
        }
        onCancel={() => setModalAction(null)}
        onConfirm={(reason) => {
          if (!modalAction) return;
          if (modalAction.kind === 'PARTNER') {
            partnerMutation.mutate({
              id: modalAction.id,
              decision: modalAction.decision,
              reason: reason || undefined,
            });
          } else if (modalAction.kind === 'DRIVER') {
            driverMutation.mutate({
              id: modalAction.id,
              decision: modalAction.decision,
            });
          } else if (modalAction.kind === 'CUSTOMER') {
            customerStatusMutation.mutate({
              id: modalAction.id,
              isActive: modalAction.nextActive,
              reason: reason || undefined,
            });
          }
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    borderRadius: RADII.md,
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: SPACING.md,
    minHeight: 44,
    marginBottom: SPACING.sm,
  },
  searchInput: {
    ...TYPOGRAPHY.body,
    flex: 1,
    paddingVertical: SPACING.sm,
  },
  filterRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  filterChip: {
    paddingHorizontal: SPACING.md,
    paddingVertical: 7,
    borderRadius: RADII.pill,
  },
  card: {
    marginBottom: SPACING.md,
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  cardTitle: {
    ...TYPOGRAPHY.title,
  },
  subText: {
    ...TYPOGRAPHY.caption,
  },
  metaStack: {
    gap: 6,
    marginBottom: SPACING.md,
  },
  iconLine: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  metaText: {
    ...TYPOGRAPHY.caption,
    flex: 1,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginLeft: 3,
    marginRight: 3,
  },
  reasonText: {
    ...TYPOGRAPHY.caption,
    marginBottom: SPACING.sm,
  },
  actionRow: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
});
