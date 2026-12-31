import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { History } from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useTheme } from '../../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, formatINR, getStatusTone, humanizeStatus } from '../../../utils/format';

export default function DeliveryHistoryTab() {
  const { palette } = useTheme();

  const dashQuery = useQuery({
    queryKey: ['delivery', 'dashboard'],
    queryFn: deliveryApi.getDashboard,
  });
  const listQuery = useQuery({
    queryKey: ['delivery', 'history'],
    queryFn: deliveryApi.listMyDeliveries,
  });

  const finished =
    listQuery.data?.filter((d) =>
      ['DELIVERED', 'CANCELLED', 'FAILED'].includes(d.status)
    ) ?? [];

  const handleRefresh = () => {
    void Promise.all([dashQuery.refetch(), listQuery.refetch()]);
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={dashQuery.isRefetching || listQuery.isRefetching}
        onRefresh={handleRefresh}
      >
        <ScreenHeader
          title="Delivery History"
          subtitle="Verified OTP handovers & completed routes"
          showBell
        />

        {dashQuery.data ? (
          <View style={styles.kpiRow}>
            <GlassCard style={styles.kpiCard} padding={SPACING.md}>
              <Text style={[styles.kpiVal, { color: palette.accentPrimary }]}>
                {dashQuery.data.completed_count}
              </Text>
              <Text style={[styles.kpiLabel, { color: palette.textSecondary }]}>
                OTP Verified Trips
              </Text>
            </GlassCard>
            <GlassCard style={styles.kpiCard} padding={SPACING.md}>
              <Text style={[styles.kpiVal, { color: palette.textPrimary }]}>
                {formatINR(dashQuery.data.estimated_earnings)}
              </Text>
              <Text style={[styles.kpiLabel, { color: palette.textSecondary }]}>
                Estimated Earnings
              </Text>
            </GlassCard>
          </View>
        ) : null}

        {listQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={18} width="55%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="80%" />
          </GlassCard>
        ) : listQuery.isError ? (
          <ErrorStateView
            message="Failed to load trip history."
            onRetry={handleRefresh}
          />
        ) : finished.length === 0 ? (
          <EmptyStateView
            icon={<History size={24} color={palette.accentPrimary} />}
            title="No completed trips yet"
            description="OTP-verified deliveries from Central Hub or Partner Pharmacies appear here."
          />
        ) : (
          finished.map((del) => (
            <GlassCard key={del.id} style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.code, { color: palette.textPrimary }]}>
                  {del.delivery_code} · #{del.order_number}
                </Text>
                <StatusPill
                  label={del.pod_verified ? 'POD VERIFIED' : humanizeStatus(del.status)}
                  tone={getStatusTone(del.status)}
                />
              </View>
              <Text style={[styles.meta, { color: palette.textSecondary }]}>
                {del.pickup_type} ({del.pickup_name}) → {del.drop_label}
              </Text>
              {del.delivered_at ? (
                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  Delivered: {formatDateTime(del.delivered_at)}
                </Text>
              ) : (
                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  Updated: {formatDateTime(del.updated_at)}
                </Text>
              )}
            </GlassCard>
          ))
        )}
      </KeyboardScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  kpiRow: { flexDirection: 'row', gap: SPACING.sm, marginBottom: SPACING.md },
  kpiCard: { flex: 1 },
  kpiVal: { ...TYPOGRAPHY.h1 },
  kpiLabel: { ...TYPOGRAPHY.caption, marginTop: 2 },
  card: { marginBottom: SPACING.sm },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  code: { ...TYPOGRAPHY.title, flex: 1 },
  meta: { ...TYPOGRAPHY.caption, marginTop: 2 },
});
