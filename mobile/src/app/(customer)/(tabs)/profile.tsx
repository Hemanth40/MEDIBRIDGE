import React, { useState } from 'react';
import { Pressable, StyleSheet, Switch, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  Bell,
  Contrast,
  Edit3,
  FileText,
  LogOut,
  MapPin,
} from 'lucide-react-native';
import { customersApi } from '../../../api/customersApi';
import { notificationsApi } from '../../../api/notificationsApi';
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
import { ErrorStateView } from '../../../components/ui/StateViews';
import { useToast } from '../../../components/ui/ToastProvider';
import { performLogout } from '../../../features/auth/logout';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';

export default function CustomerProfileTab() {
  const { palette, mode, toggleTheme } = useTheme();
  const { user, setUser } = useAuthStore();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [editing, setEditing] = useState(false);
  const [fullNameDraft, setFullNameDraft] = useState<string | null>(null);
  const [dateOfBirthDraft, setDateOfBirthDraft] = useState<string | null>(null);
  const [bloodGroupDraft, setBloodGroupDraft] = useState<string | null>(null);
  const [allergiesDraft, setAllergiesDraft] = useState<string | null>(null);
  const [confirmLogout, setConfirmLogout] = useState(false);

  const profileQuery = useQuery({
    queryKey: ['customer', 'profile'],
    queryFn: customersApi.getProfile,
  });
  const addressesQuery = useQuery({
    queryKey: ['customer', 'addresses'],
    queryFn: customersApi.listAddresses,
  });
  const notificationsQuery = useQuery({
    queryKey: ['notifications', 'badge'],
    queryFn: () => notificationsApi.listMine(30),
  });

  const fullName = fullNameDraft ?? profileQuery.data?.full_name ?? '';
  const dateOfBirth = dateOfBirthDraft ?? profileQuery.data?.date_of_birth ?? '';
  const bloodGroup = bloodGroupDraft ?? profileQuery.data?.blood_group ?? '';
  const allergies = allergiesDraft ?? profileQuery.data?.allergies_notes ?? '';

  const updateMutation = useMutation({
    mutationFn: customersApi.updateProfile,
    onSuccess: async (updated) => {
      queryClient.setQueryData(['customer', 'profile'], updated);
      if (user && updated.full_name && updated.full_name !== user.full_name) {
        await setUser({ ...user, full_name: updated.full_name });
      }
      setEditing(false);
      showSuccess('Patient profile saved.');
    },
    onError: (err) => showError(err, 'Could not update profile.'),
  });

  const handleToggleAppearance = () => {
    const nextMode = mode === 'dark' ? 'light' : 'dark';
    toggleTheme();
    customersApi
      .updateProfile({ preferred_theme: nextMode })
      .then((updated) => queryClient.setQueryData(['customer', 'profile'], updated))
      .catch(() => {
        // Local theme already persisted.
      });
  };

  const handleConfirmLogout = async () => {
    setConfirmLogout(false);
    await performLogout(queryClient);
  };

  const addresses = addressesQuery.data ?? [];
  const defaultAddr = addresses.find((a) => a.is_default) ?? addresses[0];
  const unread = notificationsQuery.data?.unread_count ?? 0;

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={profileQuery.isRefetching}
        onRefresh={() =>
          void Promise.all([
            profileQuery.refetch(),
            addressesQuery.refetch(),
            notificationsQuery.refetch(),
          ])
        }
      >
        <ScreenHeader
          eyebrow="Patient Profile"
          title="My Account"
          subtitle="Addresses, prescriptions & personal health preferences"
          showBell
        />

        <RoleIdentityCard
          roleLabel="PATIENT MEMBER"
          fullName={profileQuery.data?.full_name ?? user?.full_name ?? 'Customer'}
          email={user?.email ?? ''}
          phone={user?.phone ?? ''}
          verifiedLabel="Active"
          credentialCode={
            defaultAddr ? `${defaultAddr.label} · ${defaultAddr.postal_code}` : undefined
          }
          credentialSubtitle={
            defaultAddr
              ? `${defaultAddr.address_line1}, ${defaultAddr.city}`
              : 'Add a default delivery address'
          }
        />

        <ActionSheetList
          items={[
            {
              key: 'addresses',
              icon: <MapPin size={19} color={palette.accentPrimary} />,
              iconBg: palette.accentSoft,
              title: 'Delivery Addresses',
              subtitle: 'Doorstep & meet-at-location GPS pins',
              badgeText: `${addresses.length} saved`,
              badgeBg: palette.accentSoft,
              badgeColor: palette.accentText,
              onPress: () => router.push('/(customer)/addresses'),
            },
            {
              key: 'prescriptions',
              icon: <FileText size={19} color={palette.tertiary} />,
              iconBg: palette.tertiarySoft,
              title: 'My Prescriptions',
              subtitle: 'Uploaded scripts & pharmacist review remarks',
              onPress: () => router.push('/(customer)/prescriptions'),
            },
            {
              key: 'alerts',
              icon: <Bell size={19} color={palette.secondary} />,
              iconBg: palette.secondarySoft,
              title: 'Alerts & Notifications',
              subtitle: 'Order updates, Rx verification & delivery OTPs',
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
                  onValueChange={handleToggleAppearance}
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

        <View style={styles.sectionHeader}>
          <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
            Health Details
          </Text>
          <Pressable
            onPress={() => {
              setEditing((prev) => !prev);
              if (editing) {
                setFullNameDraft(null);
                setDateOfBirthDraft(null);
                setBloodGroupDraft(null);
                setAllergiesDraft(null);
              }
            }}
            style={[styles.editPill, { backgroundColor: palette.accentSoft }]}
          >
            <Edit3 size={13} color={palette.accentPrimary} />
            <Text style={[styles.editText, { color: palette.accentPrimary }]}>
              {editing ? 'Cancel' : 'Edit'}
            </Text>
          </Pressable>
        </View>

        {profileQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={18} width="55%" style={{ marginBottom: 12 }} />
            <SkeletonBox height={44} />
          </GlassCard>
        ) : profileQuery.isError ? (
          <ErrorStateView
            message="Could not load your patient profile."
            onRetry={() => void profileQuery.refetch()}
          />
        ) : editing ? (
          <GlassCard style={styles.card}>
            <FormInput
              label="Full Name"
              value={fullName}
              onChangeText={setFullNameDraft}
            />
            <FormInput
              label="Date of Birth (YYYY-MM-DD, Optional)"
              placeholder="1995-04-12"
              value={dateOfBirth}
              onChangeText={setDateOfBirthDraft}
            />
            <FormInput
              label="Blood Group"
              placeholder="e.g. O+, B+, AB-"
              value={bloodGroup}
              onChangeText={setBloodGroupDraft}
            />
            <FormInput
              label="Known Drug Allergies"
              placeholder="Optional notes for pharmacist verification"
              value={allergies}
              onChangeText={setAllergiesDraft}
              multiline
            />
            <PrimaryButton
              title="Save Patient Profile"
              loading={updateMutation.isPending}
              onPress={() =>
                updateMutation.mutate({
                  full_name: fullName.trim() || undefined,
                  date_of_birth: dateOfBirth.trim() || null,
                  blood_group: bloodGroup.trim() || null,
                  allergies_notes: allergies.trim() || null,
                })
              }
            />
          </GlassCard>
        ) : (
          <GlassCard padding={0} style={styles.card}>
            <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Blood Group
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {bloodGroup || 'Not specified'}
              </Text>
            </View>
            <View style={[styles.metaRow, { borderBottomColor: palette.divider }]}>
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Date of Birth
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {dateOfBirth || 'Not specified'}
              </Text>
            </View>
            <View style={[styles.metaRow, { borderBottomWidth: 0 }]}>
              <Text style={[styles.metaLabel, { color: palette.textMuted }]}>
                Drug Allergies
              </Text>
              <Text style={[styles.metaValue, { color: palette.textPrimary }]}>
                {allergies || 'None recorded'}
              </Text>
            </View>
          </GlassCard>
        )}

        <View style={[styles.sessionBar, { borderTopColor: palette.divider }]}>
          <Text
            style={[TYPOGRAPHY.caption, styles.sessionText, { color: palette.textMuted }]}
            numberOfLines={1}
          >
            Signed in as {user?.email ?? 'Customer'}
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
        title="Sign out of MediBridge?"
        description="You will need to sign in again with your credentials to place orders or view prescriptions."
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
  editPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: RADII.pill,
  },
  editText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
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
