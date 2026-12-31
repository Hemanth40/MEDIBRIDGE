import React, { useMemo, useState } from 'react';
import {
  FlatList,
  Pressable,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import { ChevronRight, Package, ShoppingBag } from 'lucide-react-native';
import { ordersApi } from '../../../api/ordersApi';
import { GlassCard } from '../../../components/ui/GlassCard';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../../utils/format';

type FilterTab = 'ALL' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED';

const TERMINAL_CANCEL_OR_REFUND = new Set([
  'CANCELLED',
  'REJECTED',
  'REFUND_PENDING',
  'REFUNDED',
]);

export default function CustomerOrdersTab() {
  const { palette } = useTheme();
  const [filter, setFilter] = useState<FilterTab>('ALL');

  const ordersQuery = useQuery({
    queryKey: ['customer', 'orders'],
    queryFn: ordersApi.listMyOrders,
  });

  const orders = useMemo(() => ordersQuery.data ?? [], [ordersQuery.data]);

  const filteredOrders = useMemo(() => {
    if (filter === 'ALL') return orders;
    if (filter === 'COMPLETED') return orders.filter((o) => o.status === 'COMPLETED');
    if (filter === 'CANCELLED') {
      return orders.filter((o) => TERMINAL_CANCEL_OR_REFUND.has(o.status));
    }
    return orders.filter(
      (o) => o.status !== 'COMPLETED' && !TERMINAL_CANCEL_OR_REFUND.has(o.status)
    );
  }, [orders, filter]);

  return (
    <ScreenBackground withBottomInset={false}>
      <View style={styles.headerWrap}>
        <ScreenHeader
          title="My Orders"
          subtitle="Track parent orders, pharmacy splits & live delivery"
          showBell
          showThemeToggle
        />
        <View style={styles.filterRow}>
          {(
            [
              { key: 'ALL', label: `All (${orders.length})` },
              { key: 'ACTIVE', label: 'Active' },
              { key: 'COMPLETED', label: 'Completed' },
              { key: 'CANCELLED', label: 'Cancelled' },
            ] as const
          ).map((tab) => {
            const active = filter === tab.key;
            return (
              <Pressable
                key={tab.key}
                onPress={() => setFilter(tab.key)}
                style={[
                  styles.chip,
                  {
                    backgroundColor: active
                      ? palette.accentSoft
                      : palette.surfaceGlass,
                    borderColor: active
                      ? palette.borderStrong
                      : palette.borderSubtle,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.chipText,
                    {
                      color: active ? palette.accentText : palette.textSecondary,
                    },
                  ]}
                >
                  {tab.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {ordersQuery.isLoading ? (
        <View style={styles.listPad}>
          {[0, 1, 2].map((i) => (
            <GlassCard key={i} style={styles.card}>
              <SkeletonBox height={18} width="52%" style={{ marginBottom: 10 }} />
              <SkeletonBox height={14} width="78%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={16} width="35%" />
            </GlassCard>
          ))}
        </View>
      ) : ordersQuery.isError ? (
        <View style={styles.listPad}>
          <ErrorStateView
            message="Could not fetch your order history."
            onRetry={() => void ordersQuery.refetch()}
          />
        </View>
      ) : (
        <FlatList
          data={filteredOrders}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.listPad}
          showsVerticalScrollIndicator={false}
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
              icon={<ShoppingBag size={24} color={palette.accentPrimary} />}
              title={filter === 'ALL' ? 'No orders placed yet' : `No ${filter.toLowerCase()} orders`}
              description="Order medicines from the catalogue and track central hub or partner pharmacy fulfilment live."
              actionLabel="Browse Catalogue"
              onAction={() => router.push('/(customer)/catalog')}
            />
          }
          renderItem={({ item: order }) => {
            const firstItem = order.items[0];
            const extraItems = Math.max(0, order.items.length - 1);
            const pkgCount = order.fulfilments?.length ?? 0;
            return (
              <Pressable
                onPress={() =>
                  router.push({
                    pathname: '/(customer)/order/[id]',
                    params: { id: order.id },
                  })
                }
              >
                <GlassCard style={styles.card}>
                  <View style={styles.rowBetween}>
                    <View style={styles.orderCodeRow}>
                      <Package size={16} color={palette.accentPrimary} />
                      <Text style={[styles.orderNo, { color: palette.textPrimary }]}>
                        #{order.order_number}
                      </Text>
                    </View>
                    <StatusPill
                      label={humanizeStatus(order.status)}
                      tone={getStatusTone(order.status)}
                    />
                  </View>

                  {firstItem ? (
                    <Text
                      style={[styles.itemsPreview, { color: palette.textPrimary }]}
                      numberOfLines={1}
                    >
                      {firstItem.medicine_name_snapshot} ({firstItem.strength_snapshot})
                      {extraItems > 0 ? ` +${extraItems} more` : ''}
                    </Text>
                  ) : null}

                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                    {formatDateTime(order.created_at)} · {order.handover_mode === 'MEET_AT_LOCATION' ? 'Meet at Location' : 'Doorstep'}
                  </Text>

                  <View style={styles.badgeRow}>
                    <StatusPill
                      label={`${order.payment_method} · ${humanizeStatus(order.payment_status)}`}
                      tone={getStatusTone(order.payment_status)}
                    />
                    {pkgCount > 0 ? (
                      <StatusPill
                        label={`${pkgCount} ${pkgCount === 1 ? 'Package' : 'Packages'}`}
                        tone="info"
                      />
                    ) : null}
                    {order.needs_intervention ? (
                      <StatusPill label="Pharmacist Attention" tone="warning" />
                    ) : null}
                  </View>

                  <View style={[styles.footerRow, { borderTopColor: palette.borderSubtle }]}>
                    <Text style={[styles.totalVal, { color: palette.accentText }]}>
                      {formatINR(order.total_amount)}
                    </Text>
                    <View style={styles.trackHint}>
                      <Text style={[styles.trackLabel, { color: palette.accentPrimary }]}>
                        Track & Details
                      </Text>
                      <ChevronRight size={16} color={palette.accentPrimary} />
                    </View>
                  </View>
                </GlassCard>
              </Pressable>
            );
          }}
        />
      )}
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  headerWrap: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.sm,
  },
  filterRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.sm,
  },
  chip: {
    paddingHorizontal: SPACING.md,
    paddingVertical: 7,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  chipText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  listPad: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.sm,
    paddingBottom: SPACING.xxxl,
  },
  card: {
    marginBottom: SPACING.md,
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 8,
  },
  orderCodeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  orderNo: {
    ...TYPOGRAPHY.title,
  },
  itemsPreview: {
    ...TYPOGRAPHY.bodyMedium,
    marginBottom: 4,
  },
  meta: {
    ...TYPOGRAPHY.caption,
  },
  badgeRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.xs,
    marginTop: SPACING.sm,
  },
  footerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: 1,
  },
  totalVal: {
    ...TYPOGRAPHY.h2,
  },
  trackHint: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  trackLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
});
