import React, { useCallback, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  AlertTriangle,
  BarChart3,
  Bike,
  Building2,
  ClipboardCheck,
  Package,
  UserCheck,
  Users,
} from 'lucide-react-native';
import { adminApi } from '../../../api/adminApi';
import { inventoryApi } from '../../../api/inventoryApi';
import { ordersApi } from '../../../api/ordersApi';
import { prescriptionsApi } from '../../../api/prescriptionsApi';
import { reportsApi } from '../../../api/reportsApi';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SegmentedControl } from '../../../components/ui/SegmentedControl';
import { ActionSheetList } from '../../../components/ui/SettingsListCard';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useDeliveryWebSocket } from '../../../hooks/useDeliveryWebSocket';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, formatINR } from '../../../utils/format';

type ActivityFilter = 'ALL' | 'PARTNER_PHARMACY' | 'DELIVERY_PARTNER' | 'CUSTOMER';

export default function AdminDashboardTab() {
  const { palette } = useTheme();
  const queryClient = useQueryClient();
  const [activityFilter, setActivityFilter] = useState<ActivityFilter>('ALL');

  const reportQuery = useQuery({
    queryKey: ['admin', 'reports', 'summary'],
    queryFn: reportsApi.getAdminSummary,
  });
  const alertsQuery = useQuery({
    queryKey: ['admin', 'inventory', 'alerts'],
    queryFn: () => inventoryApi.getAlerts(30),
  });
  const rxQueueQuery = useQuery({
    queryKey: ['admin', 'prescriptions', 'NEEDS_REVIEW'],
    queryFn: () => prescriptionsApi.listAdminQueue('NEEDS_REVIEW'),
  });
  const ordersQuery = useQuery({
    queryKey: ['admin', 'orders'],
    queryFn: () => ordersApi.listAdminOrders(),
  });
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
  const auditQuery = useQuery({
    queryKey: ['admin', 'audit-logs', 'activity', activityFilter],
    queryFn: () =>
      adminApi.listAuditLogs(20, {
        exclude_logins: true,
        role: activityFilter === 'ALL' ? undefined : activityFilter,
      }),
  });

  const handleAdminWs = useCallback(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'orders'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'order'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'prescriptions'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'prescription'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'partners'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'delivery-partners'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'customers'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit-logs'] }),
      queryClient.invalidateQueries({ queryKey: ['notifications'] }),
    ]);
  }, [queryClient]);

  const { connected: wsConnected } = useDeliveryWebSocket('admin:ops', handleAdminWs);

  const rep = reportQuery.data;
  const totalOrders = rep?.orders.total_orders ?? ordersQuery.data?.length ?? 0;
  const pendingRxCount = rxQueueQuery.data?.length ?? 0;
  const grossGmv = rep?.revenue.gross_order_value ?? '0';
  const lowStockCount = alertsQuery.data?.low_stock.length ?? 0;
  const expiringCount = alertsQuery.data?.expiring_soon.length ?? 0;
  const expiredCount = alertsQuery.data?.expired_with_stock.length ?? 0;

  const approvedPartners =
    partnersQuery.data?.filter((p) => p.verification_status === 'APPROVED').length ?? 0;
  const onlineRiders =
    driversQuery.data?.filter((d) => d.availability_status === 'ONLINE').length ?? 0;
  const customerCount = customersQuery.data?.length ?? 0;

  const interventionOrders =
    ordersQuery.data?.filter((o) => o.needs_intervention) ?? [];

  const filteredLogs = useMemo(
    () => (auditQuery.data ?? []).slice(0, 8),
    [auditQuery.data]
  );

  const handleRefresh = () => {
    void Promise.all([
      reportQuery.refetch(),
      alertsQuery.refetch(),
      rxQueueQuery.refetch(),
      ordersQuery.refetch(),
      partnersQuery.refetch(),
      driversQuery.refetch(),
      customersQuery.refetch(),
      auditQuery.refetch(),
    ]);
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={reportQuery.isRefetching || ordersQuery.isRefetching}
        onRefresh={handleRefresh}
      >
        <ScreenHeader
          eyebrow={wsConnected ? 'Live · Synced with Hub' : 'Central Command'}
          title="Operations Hub"
          showBell
          showThemeToggle
        />

        {/* 3-Column Borderless Metric Sheet */}
        <GlassCard padding={0} style={styles.card}>
          <View style={styles.kpiGrid}>
            <Pressable
              style={[styles.kpiCell, { borderRightColor: palette.divider }]}
              onPress={() => router.push('/(admin)/(tabs)/orders')}
            >
              <Text style={[styles.kpiValue, { color: palette.textPrimary }]}>
                {reportQuery.isLoading ? '—' : totalOrders}
              </Text>
              <Text style={[styles.kpiLabel, { color: palette.textMuted }]}>
                Orders
              </Text>
            </Pressable>

            <Pressable
              style={[styles.kpiCell, { borderRightColor: palette.divider }]}
              onPress={() =>
                router.push({
                  pathname: '/(admin)/(tabs)/orders',
                  params: { initialTab: 'RX' },
                })
              }
            >
              <Text style={[styles.kpiValue, { color: palette.secondary }]}>
                {rxQueueQuery.isLoading ? '—' : pendingRxCount}
              </Text>
              <Text style={[styles.kpiLabel, { color: palette.textMuted }]}>
                Rx Queue
              </Text>
            </Pressable>

            <Pressable
              style={[styles.kpiCell, { borderRightWidth: 0 }]}
              onPress={() => router.push('/(admin)/reports')}
            >
              <Text
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.68}
                style={[styles.kpiValue, { color: palette.accentPrimary }]}
              >
                {reportQuery.isLoading ? '—' : formatINR(grossGmv)}
              </Text>
              <Text style={[styles.kpiLabel, { color: palette.textMuted }]}>
                Gross Value
              </Text>
            </Pressable>
          </View>
        </GlassCard>

        {/* Pending Rx Review Spotlight */}
        <View
          style={[
            styles.spotlight,
            {
              backgroundColor:
                pendingRxCount > 0 ? palette.secondarySoft : palette.accentSoft,
              borderColor:
                pendingRxCount > 0
                  ? 'rgba(162, 62, 24, 0.16)'
                  : palette.borderSubtle,
            },
          ]}
        >
          <View
            pointerEvents="none"
            style={[
              styles.spotlightHighlight,
              {
                backgroundColor:
                  pendingRxCount > 0
                    ? 'rgba(255, 255, 255, 0.65)'
                    : palette.surfaceSpecularHighlight,
              },
            ]}
          />
          <View style={styles.spotlightTop}>
            <View style={{ flex: 1, minWidth: 0, gap: 3 }}>
              <Text
                style={[
                  styles.spotlightEyebrow,
                  {
                    color:
                      pendingRxCount > 0
                        ? palette.secondaryText
                        : palette.accentText,
                  },
                ]}
              >
                PHARMACIST SIGN-OFF
              </Text>
              <Text
                style={[
                  styles.spotlightTitle,
                  {
                    color:
                      pendingRxCount > 0
                        ? palette.secondaryText
                        : palette.textPrimary,
                  },
                ]}
              >
                {pendingRxCount > 0
                  ? `${pendingRxCount} Pending Rx Review${pendingRxCount > 1 ? 's' : ''}`
                  : 'Rx Queue Clear'}
              </Text>
              <Text
                style={[
                  styles.spotlightSub,
                  {
                    color:
                      pendingRxCount > 0
                        ? palette.secondaryText
                        : palette.textSecondary,
                  },
                ]}
              >
                {pendingRxCount > 0
                  ? 'AI-extracted prescriptions awaiting pharmacist verification.'
                  : 'All uploaded customer prescriptions have been reviewed.'}
              </Text>
            </View>
            <View
              style={[
                styles.spotlightIcon,
                {
                  backgroundColor:
                    pendingRxCount > 0
                      ? 'rgba(162, 62, 24, 0.12)'
                      : 'rgba(0, 67, 65, 0.10)',
                },
              ]}
            >
              <ClipboardCheck
                size={22}
                color={
                  pendingRxCount > 0 ? palette.secondary : palette.accentPrimary
                }
              />
            </View>
          </View>
          <View
            style={[
              styles.spotlightFooter,
              {
                borderTopColor:
                  pendingRxCount > 0
                    ? 'rgba(162, 62, 24, 0.14)'
                    : palette.divider,
              },
            ]}
          >
            <Text
              style={[
                TYPOGRAPHY.caption,
                {
                  color:
                    pendingRxCount > 0
                      ? palette.secondaryText
                      : palette.textSecondary,
                  fontWeight: '600',
                },
              ]}
            >
              {pendingRxCount > 0 ? 'Clinical verification required' : 'Queue up to date'}
            </Text>
            <PrimaryButton
              title={pendingRxCount > 0 ? 'Review Queue' : 'View Queue'}
              variant={pendingRxCount > 0 ? 'accent' : 'secondary'}
              size="sm"
              onPress={() =>
                router.push({
                  pathname: '/(admin)/(tabs)/orders',
                  params: { initialTab: 'RX' },
                })
              }
            />
          </View>
        </View>

        {interventionOrders.length > 0 ? (
          <GlassCard
            style={[
              styles.card,
              {
                borderColor: palette.statusDanger,
                borderWidth: 1,
              },
            ]}
          >
            <View style={styles.rowBetween}>
              <View style={styles.inlineRow}>
                <AlertTriangle size={18} color={palette.statusDanger} />
                <Text style={[styles.sectionHead, { color: palette.statusDanger }]}>
                  Orders Needing Decision ({interventionOrders.length})
                </Text>
              </View>
            </View>
            {interventionOrders.slice(0, 3).map((ord) => (
              <Pressable
                key={ord.id}
                onPress={() =>
                  router.push({
                    pathname: '/(admin)/orders/[id]',
                    params: { id: ord.id },
                  })
                }
                style={[styles.alertRow, { borderTopColor: palette.divider }]}
              >
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text style={[styles.itemTitle, { color: palette.textPrimary }]}>
                    Order #{ord.order_number}
                  </Text>
                  <Text style={[styles.itemMeta, { color: palette.textSecondary }]}>
                    {ord.intervention_reason ?? 'Manual pharmacy selection required'}
                  </Text>
                </View>
                <StatusPill label="Resolve" tone="danger" />
              </Pressable>
            ))}
          </GlassCard>
        ) : null}

        {/* Separated Operational Shortcuts & Stock Health */}
        <ActionSheetList
          items={[
            {
              key: 'hub-stock',
              icon: <Package size={19} color={palette.statusWarning} />,
              iconBg: palette.statusWarningSoft,
              title: 'Hub Stock Alerts',
              subtitle: `${lowStockCount} low-stock SKUs · ${expiringCount + expiredCount} near/past expiry`,
              badgeText:
                lowStockCount + expiringCount + expiredCount > 0
                  ? `${lowStockCount + expiringCount + expiredCount} alerts`
                  : 'Healthy',
              badgeBg:
                lowStockCount + expiringCount + expiredCount > 0
                  ? palette.statusWarningSoft
                  : palette.statusSuccessSoft,
              badgeColor:
                lowStockCount + expiringCount + expiredCount > 0
                  ? palette.statusWarning
                  : palette.statusSuccess,
              onPress: () => router.push('/(admin)/(tabs)/inventory'),
            },
            {
              key: 'network',
              icon: <Users size={19} color={palette.accentPrimary} />,
              iconBg: palette.accentSoft,
              title: 'Network Directory',
              subtitle: `${approvedPartners} pharmacies · ${onlineRiders} riders online · ${customerCount} customers`,
              onPress: () => router.push('/(admin)/(tabs)/partners'),
            },
            {
              key: 'reports',
              icon: <BarChart3 size={19} color={palette.tertiary} />,
              iconBg: palette.tertiarySoft,
              title: 'Reports, Refunds & Payouts',
              subtitle: `Captured ${formatINR(rep?.revenue.captured_revenue ?? '0')}`,
              onPress: () => router.push('/(admin)/reports'),
            },
          ]}
        />

        {/* Separated Human-Readable Recent Activity */}
        <View style={styles.sectionHeader}>
          <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
            Recent Activity
          </Text>
        </View>

        <View style={{ marginBottom: SPACING.md }}>
          <SegmentedControl
            value={activityFilter}
            onChange={setActivityFilter}
            options={[
              { key: 'ALL', label: 'All' },
              { key: 'PARTNER_PHARMACY', label: 'Partners' },
              { key: 'DELIVERY_PARTNER', label: 'Riders' },
              { key: 'CUSTOMER', label: 'Customers' },
            ]}
          />
        </View>

        {auditQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={16} width="75%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={14} width="50%" />
          </GlassCard>
        ) : auditQuery.isError ? (
          <ErrorStateView
            message="Failed to fetch recent activity."
            onRetry={() => void auditQuery.refetch()}
          />
        ) : filteredLogs.length === 0 ? (
          <EmptyStateView
            icon={<Package size={24} color={palette.accentPrimary} />}
            title="No activity in this category yet"
            description="Operational updates from partners, riders, and customers will appear cleanly here."
          />
        ) : (
          <GlassCard padding={0}>
            {filteredLogs.map((item, idx) => {
              const isLast = idx === filteredLogs.length - 1;
              const roleIcon =
                item.actor_role === 'PARTNER_PHARMACY' ? (
                  <Building2 size={17} color={palette.accentPrimary} />
                ) : item.actor_role === 'DELIVERY_PARTNER' ? (
                  <Bike size={17} color={palette.tertiary} />
                ) : item.actor_role === 'CUSTOMER' ? (
                  <Users size={17} color={palette.secondary} />
                ) : (
                  <UserCheck size={17} color={palette.accentPrimary} />
                );
              return (
                <View
                  key={item.id}
                  style={[
                    styles.activityRow,
                    !isLast
                      ? {
                          borderBottomWidth: StyleSheet.hairlineWidth,
                          borderBottomColor: palette.divider,
                        }
                      : null,
                  ]}
                >
                  <View
                    style={[
                      styles.activityIcon,
                      { backgroundColor: palette.surfaceLow },
                    ]}
                  >
                    {roleIcon}
                  </View>
                  <View style={styles.activityBody}>
                    <Text style={[styles.itemTitle, { color: palette.textPrimary }]}>
                      {item.summary ?? item.actor_name ?? item.action}
                    </Text>
                    <Text style={[styles.itemMeta, { color: palette.textMuted }]}>
                      {formatDateTime(item.created_at)}
                    </Text>
                  </View>
                </View>
              );
            })}
          </GlassCard>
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
  card: {
    marginBottom: SPACING.lg,
  },
  kpiGrid: {
    flexDirection: 'row',
    paddingVertical: SPACING.lg,
  },
  kpiCell: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    borderRightWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: 6,
    gap: 3,
  },
  kpiValue: {
    ...TYPOGRAPHY.h1,
    fontSize: 20,
    fontVariant: ['tabular-nums'],
  },
  kpiLabel: {
    ...TYPOGRAPHY.caption,
  },
  spotlight: {
    borderRadius: RADII.lg,
    borderWidth: 1,
    padding: SPACING.lg,
    marginBottom: SPACING.lg,
    gap: SPACING.md,
    overflow: 'hidden',
  },
  spotlightHighlight: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
  },
  spotlightFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  spotlightTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.md,
  },
  spotlightEyebrow: {
    ...TYPOGRAPHY.micro,
    fontWeight: '700',
  },
  spotlightTitle: {
    ...TYPOGRAPHY.h2,
  },
  spotlightSub: {
    ...TYPOGRAPHY.body,
    fontSize: 13,
  },
  spotlightIcon: {
    width: 42,
    height: 42,
    borderRadius: RADII.control,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  inlineRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  sectionHead: {
    ...TYPOGRAPHY.title,
  },
  alertRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingTop: SPACING.md,
    marginTop: SPACING.md,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: SPACING.xs,
    marginBottom: SPACING.sm,
  },
  sectionTitle: {
    ...TYPOGRAPHY.h2,
  },
  activityRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md + 2,
  },
  activityIcon: {
    width: 36,
    height: 36,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  activityBody: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  itemTitle: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '600',
  },
  itemMeta: {
    ...TYPOGRAPHY.caption,
  },
});
