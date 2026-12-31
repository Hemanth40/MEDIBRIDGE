import React, { useState } from 'react';
import { StyleSheet, Switch, Text, View } from 'react-native';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { Bell, Contrast, LogOut, Store } from 'lucide-react-native';
import { authApi } from '../../../api/authApi';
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

export default function PartnerProfileTab() {
  const { palette, mode, toggleTheme } = useTheme();
  const { user } = useAuthStore();
  const queryClient = useQueryClient();
  const [confirmLogout, setConfirmLogout] = useState(false);

  const profileQuery = useQuery({
    queryKey: ['partner', 'profile'],
    queryFn: authApi.getPartnerProfile,
  });
  const notificationsQuery = useQuery({
    queryKey: ['notifications', 'feed'],
    queryFn: () => notificationsApi.listMine(30),
  });

  const handleConfirmLogout = async () => {
    setConfirmLogout(false);
    await performLogout(queryClient);
  };

  const p = profileQuery.data;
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
          eyebrow="Partner Store"
          title="Pharmacy Account"
          subtitle="Registered license credentials & store status"
          showBell
        />

        {profileQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={140} />
          </GlassCard>
        ) : (
          <RoleIdentityCard
            roleLabel="PARTNER PHARMACY"
            fullName={p?.pharmacy_name ?? user?.full_name ?? 'Partner Pharmacy'}
            email={p?.contact_email ?? user?.email ?? ''}
            phone={p?.contact_phone ?? user?.phone ?? ''}
            verifiedLabel={humanizeStatus(
              p?.verification_status ?? user?.role_verification_status ?? 'PENDING'
            )}
            credentialCode={p?.drug_license_number}
            credentialSubtitle={
              p ? `${p.legal_entity_name} · Status ${p.operating_status}` : undefined
            }
            leftIcon={<Store size={24} color={palette.inversePrimary} />}
          />
        )}

        <ActionSheetList
          items={[
            {
              key: 'alerts',
              icon: <Bell size={19} color={palette.secondary} />,
              iconBg: palette.secondarySoft,
              title: 'Alerts & Notifications',
              subtitle: 'Sourcing requests, rider pickups & settlements',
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

        {p ? (
          <>
            <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
              Registered Store Details
            </Text>
            <GlassCard padding={0} style={styles.card}>
              <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Owner / Contact Name
                </Text>
                <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                  {user?.full_name ?? p.pharmacy_name}
                </Text>
              </View>
              {p.gst_number ? (
                <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                  <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                    GSTIN
                  </Text>
                  <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                    {p.gst_number}
                  </Text>
                </View>
              ) : null}
              <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Store Address
                </Text>
                <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                  {p.address_line1}, {p.city}, {p.state} — {p.postal_code}
                </Text>
              </View>
              <View
                style={[
                  styles.metaRow,
                  p.verified_at || p.rejection_reason
                    ? { borderBottomColor: palette.divider }
                    : { borderBottomWidth: 0 },
                ]}
              >
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Dispatch Coordinates
                </Text>
                <Text style={[styles.metaValue, { color: palette.textSecondary }]}>
                  {p.latitude}, {p.longitude}
                </Text>
              </View>
              {p.verified_at ? (
                <View style={[styles.metaRow, { borderBottomWidth: 0 }]}>
                  <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                    Verified Date
                  </Text>
                  <Text style={[styles.metaValue, { color: palette.statusSuccess }]}>
                    {formatDateTime(p.verified_at)}
                  </Text>
                </View>
              ) : null}
              {p.rejection_reason ? (
                <View style={[styles.metaRow, { borderBottomWidth: 0 }]}>
                  <Text style={[styles.metaLabel, { color: palette.statusDanger }]}>
                    Verification Note
                  </Text>
                  <Text style={[styles.metaValue, { color: palette.statusDanger }]}>
                    {p.rejection_reason}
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
            Signed in as {user?.email ?? 'Partner Pharmacy'}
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
        title="Sign out of Partner Portal?"
        description="Your store session will close on this device until you sign in again."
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
