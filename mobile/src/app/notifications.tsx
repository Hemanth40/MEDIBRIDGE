import React from 'react';
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Redirect, router } from 'expo-router';
import { Bell, CheckCheck } from 'lucide-react-native';
import { notificationsApi } from '../api/notificationsApi';
import { GlassCard } from '../components/ui/GlassCard';
import { PrimaryButton } from '../components/ui/PrimaryButton';
import { ScreenBackground } from '../components/ui/ScreenBackground';
import { ScreenHeader } from '../components/ui/ScreenHeader';
import { SkeletonBox } from '../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../components/ui/StateViews';
import { StatusPill } from '../components/ui/StatusPill';
import { useToast } from '../components/ui/ToastProvider';
import { useAuthStore } from '../store/authStore';
import { useTheme } from '../theme/ThemeContext';
import { NotificationItem } from '../types/phase8';
import { RoleCode } from '../types/auth';
import { SPACING, TYPOGRAPHY } from '../theme/tokens';

function navigateForNotification(role: RoleCode, item: NotificationItem): void {
  const refType = item.reference_type?.toLowerCase();
  const refId = item.reference_id;

  if (role === 'CUSTOMER') {
    if (refType === 'order' && refId) {
      router.push({ pathname: '/(customer)/order/[id]', params: { id: refId } });
      return;
    }
    if (refType === 'prescription') {
      router.push('/(customer)/prescriptions');
      return;
    }
    router.push('/(customer)/(tabs)/orders');
    return;
  }

  if (role === 'ADMIN_PHARMACIST') {
    if (refType === 'order' && refId) {
      router.push({ pathname: '/(admin)/orders/[id]', params: { id: refId } });
      return;
    }
    if (refType === 'prescription' && refId) {
      router.push({ pathname: '/(admin)/prescriptions/[id]', params: { id: refId } });
      return;
    }
    if (refType === 'refund') {
      router.push('/(admin)/reports');
      return;
    }
    if (refType === 'partner' || refType === 'delivery_partner') {
      router.push('/(admin)/(tabs)/partners');
      return;
    }
    router.push('/(admin)/(tabs)/dashboard');
    return;
  }

  if (role === 'PARTNER_PHARMACY') {
    if (
      refType === 'settlement' ||
      (refType === 'fulfilment' && /settlement|payout/i.test(item.title))
    ) {
      router.push('/(partner)/(tabs)/history');
      return;
    }
    router.push('/(partner)/(tabs)/requests');
    return;
  }

  if (role === 'DELIVERY_PARTNER') {
    if (refType === 'delivery' && /assign|offered/i.test(item.title)) {
      router.push('/(delivery)/(tabs)/assignments');
      return;
    }
    router.push('/(delivery)/(tabs)/home');
  }
}

export default function NotificationsScreen() {
  const { palette } = useTheme();
  const { user, accessToken, hydrated } = useAuthStore();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const feedQuery = useQuery({
    queryKey: ['notifications', 'feed'],
    queryFn: () => notificationsApi.listMine(50),
    enabled: Boolean(accessToken && user),
  });

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ['notifications'] });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => notificationsApi.markRead(id),
    onSuccess: invalidate,
    onError: (err) => showError(err, 'Unable to mark alert read.'),
  });

  const markAllMutation = useMutation({
    mutationFn: () => notificationsApi.markAllRead(),
    onSuccess: async () => {
      await invalidate();
      showSuccess('All notifications marked read.');
    },
    onError: (err) => showError(err, 'Unable to update notifications.'),
  });

  if (hydrated && (!accessToken || !user)) {
    return <Redirect href="/(auth)/login" />;
  }

  const items = feedQuery.data?.items ?? [];
  const unreadCount = feedQuery.data?.unread_count ?? 0;

  return (
    <ScreenBackground withBottomInset>
      <View style={styles.screenPad}>
        <ScreenHeader
          showBack
          title="Notifications"
          subtitle={`${unreadCount} unread alert(s)`}
          rightSlot={
            unreadCount > 0 ? (
              <PrimaryButton
                title="Read All"
                variant="glass"
                size="sm"
                loading={markAllMutation.isPending}
                onPress={() => markAllMutation.mutate()}
              />
            ) : undefined
          }
        />

        {feedQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={18} width="60%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="90%" />
          </GlassCard>
        ) : feedQuery.isError ? (
          <ErrorStateView
            message="Failed to load notifications."
            onRetry={() => feedQuery.refetch()}
          />
        ) : items.length === 0 ? (
          <EmptyStateView
            icon={<Bell size={24} color={palette.accentPrimary} />}
            title="All caught up"
            description="Order updates, prescription reviews, delivery events, refunds, and settlements appear here."
          />
        ) : (
          <FlatList
            data={items}
            keyExtractor={(item) => item.id}
            showsVerticalScrollIndicator={false}
            contentContainerStyle={styles.listPad}
            refreshControl={
              <RefreshControl
                refreshing={feedQuery.isRefetching}
                onRefresh={() => void feedQuery.refetch()}
                tintColor={palette.accentPrimary}
              />
            }
            renderItem={({ item }) => (
              <Pressable
                onPress={() => {
                  if (!item.is_read) {
                    markReadMutation.mutate(item.id);
                  }
                  if (user) {
                    navigateForNotification(user.active_role, item);
                  }
                }}
              >
                <GlassCard
                  style={[
                    styles.card,
                    !item.is_read ? { borderColor: palette.accentPrimary } : undefined,
                  ]}
                >
                  <View style={styles.rowBetween}>
                    <Text style={[styles.itemTitle, { color: palette.textPrimary }]}>
                      {item.title}
                    </Text>
                    <StatusPill
                      label={item.is_read ? item.category : `NEW · ${item.category}`}
                      tone={item.is_read ? 'neutral' : 'success'}
                    />
                  </View>
                  <Text style={[styles.body, { color: palette.textSecondary }]}>
                    {item.body}
                  </Text>
                  <View style={styles.footerRow}>
                    <Text style={[styles.time, { color: palette.textMuted }]}>
                      {new Date(item.created_at).toLocaleString()}
                    </Text>
                    {item.is_read ? (
                      <CheckCheck size={14} color={palette.textMuted} />
                    ) : (
                      <Text style={[styles.openHint, { color: palette.accentText }]}>
                        Tap to open →
                      </Text>
                    )}
                  </View>
                </GlassCard>
              </Pressable>
            )}
          />
        )}
      </View>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  screenPad: {
    flex: 1,
    paddingHorizontal: SPACING.lg,
  },
  listPad: {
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
    marginBottom: 6,
  },
  itemTitle: {
    ...TYPOGRAPHY.title,
    flex: 1,
  },
  body: {
    ...TYPOGRAPHY.body,
    marginBottom: 8,
  },
  footerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  time: {
    ...TYPOGRAPHY.micro,
  },
  openHint: {
    ...TYPOGRAPHY.micro,
    fontWeight: '700',
  },
});
