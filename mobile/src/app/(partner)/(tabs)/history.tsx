import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { History, Wallet } from 'lucide-react-native';
import { partnerApi } from '../../../api/partnerApi';
import { paymentsApi } from '../../../api/paymentsApi';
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

export default function PartnerHistoryTab() {
  const { palette } = useTheme();

  const reqQuery = useQuery({
    queryKey: ['partner', 'requests'],
    queryFn: () => partnerApi.listRequests(),
  });
  const settlementsQuery = useQuery({
    queryKey: ['partner', 'settlements'],
    queryFn: paymentsApi.listPartnerSettlements,
  });

  const historyItems =
    reqQuery.data?.filter((r) =>
      ['PICKED_UP', 'COMPLETED', 'REJECTED', 'CANCELLED', 'EXPIRED'].includes(r.status)
    ) ?? [];
  const settlements = settlementsQuery.data ?? [];

  const handleRefresh = () => {
    void Promise.all([reqQuery.refetch(), settlementsQuery.refetch()]);
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={reqQuery.isRefetching || settlementsQuery.isRefetching}
        onRefresh={handleRefresh}
      >
        <ScreenHeader
          title="History & Settlements"
          subtitle="Completed handovers & platform payout ledger"
          showBell
        />

        {settlements.length > 0 ? (
          <GlassCard elevated style={styles.card}>
            <View style={styles.walletHeader}>
              <Wallet size={18} color={palette.accentPrimary} />
              <Text style={[styles.reqCode, { color: palette.textPrimary }]}>
                Partner Settlements ({settlements.length})
              </Text>
            </View>
            {settlements.map((s) => (
              <View key={s.id} style={styles.settleRow}>
                <View style={styles.rowBetween}>
                  <Text style={[styles.meta, { color: palette.textPrimary, fontWeight: '600' }]}>
                    {s.package_code ?? s.order_number ?? 'Settlement'} · Net{' '}
                    {formatINR(s.net_payable)}
                  </Text>
                  <StatusPill
                    label={humanizeStatus(s.status)}
                    tone={getStatusTone(s.status)}
                  />
                </View>
                <Text style={[styles.meta, { color: palette.textSecondary }]}>
                  Gross {formatINR(s.gross_amount)} · Fee {formatINR(s.commission_amount)}
                  {s.settled_at ? ` · Settled ${formatDateTime(s.settled_at)}` : ''}
                </Text>
              </View>
            ))}
          </GlassCard>
        ) : null}

        {reqQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={20} width="55%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="80%" />
          </GlassCard>
        ) : reqQuery.isError ? (
          <ErrorStateView
            message="Failed to load handover history."
            onRetry={handleRefresh}
          />
        ) : historyItems.length === 0 ? (
          <EmptyStateView
            icon={<History size={24} color={palette.accentPrimary} />}
            title="No completed handovers yet"
            description="Completed rider handovers and past sourcing responses appear here."
          />
        ) : (
          historyItems.map((req) => (
            <GlassCard key={req.id} style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={[styles.reqCode, { color: palette.textPrimary }]}>
                  {req.request_code}
                </Text>
                <StatusPill
                  label={humanizeStatus(req.status)}
                  tone={getStatusTone(req.status)}
                />
              </View>
              {req.items.map((item) => (
                <Text key={item.id} style={[styles.meta, { color: palette.textSecondary }]}>
                  • {item.medicine_name} × {item.confirmed_qty ?? item.requested_qty}
                  {item.confirmed_unit_price
                    ? ` @ ${formatINR(item.confirmed_unit_price)}`
                    : ''}
                </Text>
              ))}
              {req.partner_remarks ? (
                <Text style={[styles.meta, { color: palette.textMuted, marginTop: 4 }]}>
                  Note: {req.partner_remarks}
                </Text>
              ) : null}
              <Text style={[styles.meta, { color: palette.textMuted, marginTop: 4 }]}>
                Updated {formatDateTime(req.updated_at)}
              </Text>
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
  card: { marginBottom: SPACING.sm },
  walletHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 8,
  },
  settleRow: { paddingVertical: 6 },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  reqCode: { ...TYPOGRAPHY.title },
  meta: { ...TYPOGRAPHY.caption },
});
