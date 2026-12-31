import React, { useState } from 'react';
import { StyleSheet, Switch, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  BarChart3,
  Bell,
  Contrast,
  Edit3,
  FlaskConical,
  LogOut,
  ShieldCheck,
} from 'lucide-react-native';
import { authApi } from '../../../api/authApi';
import { notificationsApi } from '../../../api/notificationsApi';
import { ordersApi } from '../../../api/ordersApi';
import { reportsApi } from '../../../api/reportsApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { RoleIdentityCard } from '../../../components/ui/RoleIdentityCard';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { ActionSheetList } from '../../../components/ui/SettingsListCard';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { useToast } from '../../../components/ui/ToastProvider';
import { performLogout } from '../../../features/auth/logout';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, formatINR } from '../../../utils/format';

export default function AdminProfileTab() {
  const { palette, mode, toggleTheme } = useTheme();
  const { user } = useAuthStore();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [editing, setEditing] = useState(false);
  const [regNoDraft, setRegNoDraft] = useState<string | null>(null);
  const [authorityDraft, setAuthorityDraft] = useState<string | null>(null);
  const [qualificationDraft, setQualificationDraft] = useState<string | null>(null);
  const [confirmLogout, setConfirmLogout] = useState(false);

  const profileQuery = useQuery({
    queryKey: ['admin', 'pharmacist-profile'],
    queryFn: authApi.getPharmacistProfile,
  });
  const reportsQuery = useQuery({
    queryKey: ['admin', 'reports', 'summary'],
    queryFn: reportsApi.getAdminSummary,
  });
  const notificationsQuery = useQuery({
    queryKey: ['notifications', 'feed'],
    queryFn: () => notificationsApi.listMine(30),
  });
  const policyQuery = useQuery({
    queryKey: ['orders', 'policy'],
    queryFn: ordersApi.getOrderPolicy,
  });

  const regNo = regNoDraft ?? profileQuery.data?.registration_number ?? '';
  const authority = authorityDraft ?? profileQuery.data?.licensing_authority ?? '';
  const qualification = qualificationDraft ?? profileQuery.data?.qualification ?? '';

  const policyMutation = useMutation({
    mutationFn: (nextAllow: boolean) => ordersApi.updateOrderPolicy(nextAllow),
    onSuccess: (updated) => {
      queryClient.setQueryData(['orders', 'policy'], updated);
      showSuccess(
        updated.allow_orders_without_prescription
          ? 'Updated: customers can place orders without prescriptions.'
          : 'Updated: prescriptions required for Rx medicines.'
      );
    },
    onError: (err) => showError(err, 'Could not update testing order policy.'),
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      authApi.upsertPharmacistProfile({
        registration_number: regNo.trim(),
        licensing_authority: authority.trim(),
        qualification: qualification.trim() || undefined,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['admin', 'pharmacist-profile'], updated);
      setRegNoDraft(null);
      setAuthorityDraft(null);
      setQualificationDraft(null);
      setEditing(false);
      showSuccess('Pharmacist license credentials saved.');
    },
    onError: (err) => showError(err, 'Could not save pharmacist credentials.'),
  });

  const handleConfirmLogout = async () => {
    setConfirmLogout(false);
    await performLogout(queryClient);
  };

  const unreadCount = notificationsQuery.data?.unread_count ?? 0;
  const gmvLabel = reportsQuery.data
    ? formatINR(reportsQuery.data.revenue.gross_order_value)
    : undefined;

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={profileQuery.isRefetching}
        onRefresh={() =>
          void Promise.all([
            profileQuery.refetch(),
            reportsQuery.refetch(),
            notificationsQuery.refetch(),
            policyQuery.refetch(),
          ])
        }
      >
        <ScreenHeader
          eyebrow="Role & Credentials"
          title="Pharmacist Account"
          subtitle="Authorized clinical reviewer profile & operations"
          showBell
        />

        <RoleIdentityCard
          roleLabel="ADMIN PHARMACIST"
          fullName={user?.full_name ?? 'Admin Pharmacist'}
          email={user?.email ?? ''}
          phone={user?.phone ?? ''}
          verifiedLabel={
            profileQuery.data?.is_authorized_reviewer ? 'Authorized' : 'Pending'
          }
          credentialCode={regNo || undefined}
          credentialSubtitle={authority || undefined}
          leftIcon={<ShieldCheck size={24} color={palette.inversePrimary} />}
        />

        <ActionSheetList
          items={[
            {
              key: 'reports',
              icon: <BarChart3 size={19} color={palette.accentPrimary} />,
              iconBg: palette.accentSoft,
              title: 'Operations Reports & Settlements',
              subtitle: 'Revenue, partner payouts & refunds',
              badgeText: gmvLabel,
              badgeBg: palette.statusSuccessSoft,
              badgeColor: palette.statusSuccess,
              onPress: () => router.push('/(admin)/reports'),
            },
            {
              key: 'alerts',
              icon: <Bell size={19} color={palette.secondary} />,
              iconBg: palette.secondarySoft,
              title: 'Alerts & Notifications',
              subtitle: 'Partner signups, rider updates & orders',
              badgeText: unreadCount > 0 ? `${unreadCount} new` : '0 unread',
              badgeBg: unreadCount > 0 ? palette.secondarySoft : palette.surfaceLow,
              badgeColor: unreadCount > 0 ? palette.secondary : palette.textSecondary,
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
            ...(policyQuery.data?.testing_mode !== false
              ? [
                  {
                    key: 'rx-waiver',
                    icon: <FlaskConical size={19} color={palette.accentPrimary} />,
                    iconBg: palette.accentSoft,
                    title: 'Allow Orders Without Rx',
                    subtitle: 'Customers can place Rx orders without uploading prescriptions',
                    rightElement: (
                      <Switch
                        value={Boolean(policyQuery.data?.allow_orders_without_prescription)}
                        disabled={policyMutation.isPending}
                        onValueChange={(next) => policyMutation.mutate(next)}
                        trackColor={{
                          false: palette.surfaceHigh,
                          true: palette.accentPrimary,
                        }}
                        thumbColor="#FFFFFF"
                      />
                    ),
                  },
                ]
              : []),
          ]}
        />

        <View style={styles.sectionHeader}>
          <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
            Clinical Registration
          </Text>
          <PrimaryButton
            title={editing ? 'Cancel' : 'Edit'}
            variant="glass"
            size="sm"
            leftIcon={<Edit3 size={13} color={palette.accentText} />}
            onPress={() => {
              setEditing((prev) => !prev);
              if (editing) {
                setRegNoDraft(null);
                setAuthorityDraft(null);
                setQualificationDraft(null);
              }
            }}
          />
        </View>

        {profileQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={18} width="65%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={16} width="85%" />
          </GlassCard>
        ) : editing ? (
          <GlassCard style={styles.card}>
            <FormInput
              label="Pharmacy Council Registration No."
              placeholder="e.g. KA-PHARM-2026-1042"
              autoCapitalize="characters"
              value={regNo}
              onChangeText={setRegNoDraft}
            />
            <FormInput
              label="Licensing Authority"
              placeholder="e.g. Karnataka State Pharmacy Council"
              value={authority}
              onChangeText={setAuthorityDraft}
            />
            <FormInput
              label="Qualification (Optional)"
              placeholder="e.g. M.Pharm, Clinical Pharmacy"
              value={qualification}
              onChangeText={setQualificationDraft}
            />
            <PrimaryButton
              title="Save Registration Profile"
              loading={saveMutation.isPending}
              disabled={regNo.trim().length < 3 || authority.trim().length < 3}
              onPress={() => saveMutation.mutate()}
            />
          </GlassCard>
        ) : (
          <GlassCard padding={0} style={styles.card}>
            <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Pharmacy Council Reg. No.
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {regNo || 'Not added'}
              </Text>
            </View>
            <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Licensing Authority
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {authority || 'Not added'}
              </Text>
            </View>
            <View
              style={[
                styles.metaRow,
                profileQuery.data?.verified_at
                  ? { borderBottomColor: palette.divider }
                  : { borderBottomWidth: 0 },
              ]}
            >
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Qualification
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {qualification || 'Authorized Clinical Pharmacist'}
              </Text>
            </View>
            {profileQuery.data?.verified_at ? (
              <View style={[styles.metaRow, { borderBottomWidth: 0 }]}>
                <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                  Verified Timestamp
                </Text>
                <Text style={[styles.metaValue, { color: palette.statusSuccess }]}>
                  {formatDateTime(profileQuery.data.verified_at)}
                </Text>
              </View>
            ) : null}
          </GlassCard>
        )}

        <View style={[styles.sessionBar, { borderTopColor: palette.divider }]}>
          <Text
            style={[TYPOGRAPHY.caption, styles.sessionText, { color: palette.textMuted }]}
            numberOfLines={1}
          >
            Signed in as {user?.email ?? 'Admin Pharmacist'}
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
        title="Sign out of Operations Hub?"
        description="Your clinical session will close on this device until you sign back in."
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
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  sectionTitle: {
    ...TYPOGRAPHY.h2,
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
