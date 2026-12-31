import React, { useState } from 'react';
import { StyleSheet, Switch, Text, View } from 'react-native';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { Bell, Bike, Contrast, LogOut } from 'lucide-react-native';
import { deliveryApi } from '../../../api/deliveryApi';
import { notificationsApi } from '../../../api/notificationsApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { RoleIdentityCard } from '../../../components/ui/RoleIdentityCard';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { ActionSheetList } from '../../../components/ui/SettingsListCard';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { performLogout } from '../../../features/auth/logout';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, humanizeStatus } from '../../../utils/format';

export default function DeliveryProfileTab() {
  const { palette, mode, toggleTheme } = useTheme();
  const { user } = useAuthStore();
  const queryClient = useQueryClient();
  const [confirmLogout, setConfirmLogout] = useState(false);

  const profileQuery = useQuery({
    queryKey: ['delivery', 'profile'],
    queryFn: deliveryApi.getProfile,
  });
  const notificationsQuery = useQuery({
    queryKey: ['notifications', 'feed'],
    queryFn: () => notificationsApi.listMine(30),
  });

  const handleConfirmLogout = async () => {
    setConfirmLogout(false);
    await performLogout(queryClient);
  };

  const drv = profileQuery.data;
  const unread = notificationsQuery.data?.unread_count ?? 0;

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={profileQuery.isRefetching}
        onRefresh={() =>
          void Promise.all([profileQuery.refetch(), notificationsQuery.refetch()])
        }
      >
        <ScreenHeader
          eyebrow="Courier Credentials"
          title="Rider Profile"
          subtitle="Vehicle registration, driving license & shift preferences"
          showBell
        />

        {profileQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={140} />
          </GlassCard>
        ) : (
          <RoleIdentityCard
            roleLabel={`DELIVERY PARTNER · ${drv?.availability_status ?? 'OFFLINE'}`}
            fullName={drv?.full_name ?? user?.full_name ?? 'Delivery Partner'}
            email={user?.email ?? ''}
            phone={drv?.phone ?? user?.phone ?? ''}
            verifiedLabel={humanizeStatus(
              drv?.verification_status ??
                user?.role_verification_status ??
                'PENDING'
            )}
            credentialCode={
              drv ? `${drv.vehicle_type} · ${drv.vehicle_registration}` : undefined
            }
            credentialSubtitle={
              drv ? `DL: ${drv.driving_license_number}` : undefined
            }
            leftIcon={<Bike size={24} color={palette.inversePrimary} />}
          />
        )}

        <ActionSheetList
          items={[
            {
              key: 'alerts',
              icon: <Bell size={19} color={palette.secondary} />,
              iconBg: palette.secondarySoft,
              title: 'Dispatch Alerts & Notifications',
              subtitle: 'New package offers & handover notices',
              badgeText: unread > 0 ? `${unread} new` : '0 unread',
              badgeBg: unread > 0 ? palette.secondarySoft : palette.surfaceLow,
              badgeColor: unread > 0 ? palette.secondary : palette.textSecondary,
              onPress: () => router.push('/notifications'),
            },
            {
              key: 'theme',
              icon: <Contrast size={19} color={palette.textSecondary} />,
              title: mode === 'dark' ? 'Dark Forest Theme' : 'Sunlit Warm Theme',
              subtitle: 'Switch between light and dark display',
              rightElement: (
                <Switch
                  value={mode === 'dark'}
                  onValueChange={toggleTheme}
                  trackColor={{
                    false: palette.surfaceHigh,
                    true: palette.accentPrimary,
                  }}
                  thumbColor="#FFFFFF"
                />
              ),
            },
          ]}
        />

        {drv ? (
          <>
            <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
              Vehicle & Telemetry
            </Text>
            <GlassCard padding={0} style={styles.card}>
              <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Vehicle Class & Plate
                </Text>
                <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                  {drv.vehicle_type} · {drv.vehicle_registration}
                </Text>
              </View>
              <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Driving License No.
                </Text>
                <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                  {drv.driving_license_number}
                </Text>
              </View>
              {drv.current_latitude && drv.current_longitude ? (
                <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                  <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                    Last GPS Telemetry
                  </Text>
                  <Text style={[styles.metaValue, { color: palette.textSecondary }]}>
                    {drv.current_latitude}, {drv.current_longitude} ·{' '}
                    {formatDateTime(drv.last_location_at)}
                  </Text>
                </View>
              ) : null}
              {drv.verified_at ? (
                <View style={[styles.metaRow, { borderBottomWidth: 0 }]}>
                  <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                    Verified Timestamp
                  </Text>
                  <Text style={[styles.metaValue, { color: palette.statusSuccess }]}>
                    {formatDateTime(drv.verified_at)}
                  </Text>
                </View>
              ) : null}
            </GlassCard>
          </>
        ) : null}

        <View style={[styles.sessionBar, { borderTopColor: palette.divider }]}>
          <Text
            style={[TYPOGRAPHY.caption, styles.sessionText, { color: palette.textMuted }]}
            numberOfLines={1}
          >
            Signed in as {user?.email ?? 'Delivery Partner'}
          </Text>
          <PrimaryButton
            title="Sign Out"
            variant="destructive"
            size="sm"
            onPress={() => setConfirmLogout(true)}
            leftIcon={<LogOut size={15} color={palette.statusDanger} />}
          />
        </View>
      </KeyboardScrollView>

      <ConfirmModal
        visible={confirmLogout}
        title="Sign out of Delivery App?"
        description="Background GPS tracking stops automatically when you sign out."
        confirmLabel="Sign Out"
        variant="danger"
        onCancel={() => setConfirmLogout(false)}
        onConfirm={() => void handleConfirmLogout()}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  sectionTitle: {
    ...TYPOGRAPHY.h2,
    marginTop: SPACING.xs,
    marginBottom: SPACING.sm,
  },
  card: {
    marginBottom: SPACING.lg,
  },
  metaRow: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md + 2,
    borderBottomWidth: StyleSheet.hairlineWidth,
    gap: 3,
  },
  metaLabel: {
    ...TYPOGRAPHY.caption,
  },
  metaValue: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '600',
  },
  sessionBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.md,
    paddingTop: SPACING.md,
    marginTop: SPACING.xs,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  sessionText: {
    flex: 1,
    minWidth: 0,
  },
});
