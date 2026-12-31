import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Location from 'expo-location';
import {
  Check,
  Crosshair,
  Edit3,
  MapPin,
  Plus,
  Trash2,
} from 'lucide-react-native';
import { z } from 'zod';
import { customersApi } from '../../api/customersApi';
import { ConfirmModal } from '../../components/ui/ConfirmModal';
import { FormInput } from '../../components/ui/FormInput';
import { GlassCard } from '../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { IconButton, PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../components/ui/StateViews';
import { StatusPill } from '../../components/ui/StatusPill';
import { useToast } from '../../components/ui/ToastProvider';
import { useTheme } from '../../theme/ThemeContext';
import { SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { CustomerAddress } from '../../types/auth';

const addressSchema = z.object({
  label: z.string().min(1, 'Label required (e.g. Home)'),
  recipient_name: z.string().min(2, 'Recipient name required'),
  recipient_phone: z.string().regex(/^\+?[1-9]\d{7,14}$/, 'Enter valid phone number'),
  address_line1: z.string().min(4, 'Street / house address required'),
  address_line2: z.string().optional(),
  landmark: z.string().optional(),
  city: z.string().min(2, 'City required'),
  state: z.string().min(2, 'State required'),
  postal_code: z.string().min(4, 'Postal code required'),
  latitude: z
    .string()
    .optional()
    .refine(
      (v) =>
        !v?.trim() ||
        (/^-?\d+(?:\.\d+)?$/.test(v.trim()) &&
          Number(v.trim()) >= -90 &&
          Number(v.trim()) <= 90),
      'Latitude must be between -90 and 90'
    ),
  longitude: z
    .string()
    .optional()
    .refine(
      (v) =>
        !v?.trim() ||
        (/^-?\d+(?:\.\d+)?$/.test(v.trim()) &&
          Number(v.trim()) >= -180 &&
          Number(v.trim()) <= 180),
      'Longitude must be between -180 and 180'
    ),
});

type AddressForm = z.infer<typeof addressSchema>;

const EMPTY_VALUES: AddressForm = {
  label: 'Home',
  recipient_name: '',
  recipient_phone: '+91',
  address_line1: '',
  address_line2: '',
  landmark: '',
  city: '',
  state: '',
  postal_code: '',
  latitude: '',
  longitude: '',
};

export default function CustomerAddressesScreen() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deletingAddr, setDeletingAddr] = useState<CustomerAddress | null>(null);
  const [capturingGps, setCapturingGps] = useState(false);

  const addressesQuery = useQuery({
    queryKey: ['customer', 'addresses'],
    queryFn: customersApi.listAddresses,
  });

  const {
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<AddressForm>({
    resolver: zodResolver(addressSchema),
    defaultValues: EMPTY_VALUES,
  });

  const saveMutation = useMutation({
    mutationFn: async (vals: AddressForm) => {
      const lat = vals.latitude?.trim();
      const lng = vals.longitude?.trim();
      const payload = {
        label: vals.label.trim(),
        recipient_name: vals.recipient_name.trim(),
        recipient_phone: vals.recipient_phone.trim(),
        address_line1: vals.address_line1.trim(),
        address_line2: vals.address_line2?.trim() || '',
        landmark: vals.landmark?.trim() || '',
        city: vals.city.trim(),
        state: vals.state.trim(),
        postal_code: vals.postal_code.trim(),
        latitude: lat ? lat : undefined,
        longitude: lng ? lng : undefined,
      };
      if (editingId) {
        return customersApi.updateAddress(editingId, {
          ...payload,
          latitude: lat || null,
          longitude: lng || null,
        });
      }
      return customersApi.createAddress({
        ...payload,
        address_line2: payload.address_line2 || undefined,
        landmark: payload.landmark || undefined,
        is_default: false,
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'addresses'] });
      showSuccess(editingId ? 'Address updated.' : 'Delivery address saved.');
      setShowForm(false);
      setEditingId(null);
      reset(EMPTY_VALUES);
    },
    onError: (err) => showError(err, 'Could not save address.'),
  });

  const defaultMutation = useMutation({
    mutationFn: customersApi.setDefaultAddress,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'addresses'] });
      showSuccess('Default address updated.');
    },
    onError: (err) => showError(err, 'Could not set default address.'),
  });

  const deleteMutation = useMutation({
    mutationFn: customersApi.deleteAddress,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'addresses'] });
      setDeletingAddr(null);
      showSuccess('Address deleted.');
    },
    onError: (err) => showError(err, 'Could not delete address.'),
  });

  const handleOpenCreate = () => {
    setEditingId(null);
    reset(EMPTY_VALUES);
    setShowForm((prev) => (editingId ? true : !prev));
  };

  const handleOpenEdit = (addr: CustomerAddress) => {
    setEditingId(addr.id);
    reset({
      label: addr.label,
      recipient_name: addr.recipient_name,
      recipient_phone: addr.recipient_phone,
      address_line1: addr.address_line1,
      address_line2: addr.address_line2 ?? '',
      landmark: addr.landmark ?? '',
      city: addr.city,
      state: addr.state,
      postal_code: addr.postal_code,
      latitude: addr.latitude ?? '',
      longitude: addr.longitude ?? '',
    });
    setShowForm(true);
  };

  const handleUseCurrentGps = async () => {
    setCapturingGps(true);
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        showError(new Error('Location permission denied. Enter coordinates manually if needed.'));
        return;
      }
      const pos = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      setValue('latitude', pos.coords.latitude.toFixed(6));
      setValue('longitude', pos.coords.longitude.toFixed(6));
      showSuccess('GPS coordinates captured.');
    } catch (err) {
      showError(err, 'Unable to read GPS coordinates.');
    } finally {
      setCapturingGps(false);
    }
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={addressesQuery.isRefetching}
        onRefresh={() => void addressesQuery.refetch()}
      >
        <ScreenHeader
          showBack
          fallbackHref="/(customer)/(tabs)/profile"
          title="Delivery Addresses"
          subtitle="Saved locations for doorstep & meet-at-location delivery"
          rightSlot={
            <PrimaryButton
              title={showForm ? 'Close' : 'Add New'}
              variant="secondary"
              size="sm"
              leftIcon={<Plus size={14} color={palette.accentPrimary} />}
              onPress={handleOpenCreate}
            />
          }
        />

        {showForm ? (
          <GlassCard elevated style={styles.card}>
            <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
              {editingId ? 'Edit Delivery Address' : 'New Delivery Address'}
            </Text>

            <Controller
              control={control}
              name="label"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="Label"
                  placeholder="Home / Clinic / Office"
                  value={value}
                  onChangeText={onChange}
                  error={errors.label?.message}
                />
              )}
            />
            <Controller
              control={control}
              name="recipient_name"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="Recipient Name"
                  placeholder="Full Name"
                  value={value}
                  onChangeText={onChange}
                  error={errors.recipient_name?.message}
                />
              )}
            />
            <Controller
              control={control}
              name="recipient_phone"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="Recipient Phone"
                  placeholder="+919876543210"
                  keyboardType="phone-pad"
                  value={value}
                  onChangeText={onChange}
                  error={errors.recipient_phone?.message}
                />
              )}
            />
            <Controller
              control={control}
              name="address_line1"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="House / Street Address"
                  placeholder="14 Residency Road"
                  value={value}
                  onChangeText={onChange}
                  error={errors.address_line1?.message}
                />
              )}
            />
            <Controller
              control={control}
              name="address_line2"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="Apartment / Floor (Optional)"
                  placeholder="2nd Floor, Block B"
                  value={value ?? ''}
                  onChangeText={onChange}
                />
              )}
            />
            <Controller
              control={control}
              name="landmark"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="Landmark (Optional)"
                  placeholder="Near Metro Gate"
                  value={value ?? ''}
                  onChangeText={onChange}
                />
              )}
            />
            <View style={styles.twoCol}>
              <View style={{ flex: 1 }}>
                <Controller
                  control={control}
                  name="city"
                  render={({ field: { onChange, value } }) => (
                    <FormInput
                      label="City"
                      placeholder="Bengaluru"
                      value={value}
                      onChangeText={onChange}
                      error={errors.city?.message}
                    />
                  )}
                />
              </View>
              <View style={{ flex: 1 }}>
                <Controller
                  control={control}
                  name="postal_code"
                  render={({ field: { onChange, value } }) => (
                    <FormInput
                      label="Postal Code"
                      placeholder="560001"
                      value={value}
                      onChangeText={onChange}
                      error={errors.postal_code?.message}
                    />
                  )}
                />
              </View>
            </View>
            <Controller
              control={control}
              name="state"
              render={({ field: { onChange, value } }) => (
                <FormInput
                  label="State"
                  placeholder="Karnataka"
                  value={value}
                  onChangeText={onChange}
                  error={errors.state?.message}
                />
              )}
            />

            <Text style={[styles.gpsTitle, { color: palette.textSecondary }]}>
              GPS Pin (Improves Distance & Routing)
            </Text>
            <PrimaryButton
              title={capturingGps ? 'Locating...' : 'Use Current Location'}
              variant="secondary"
              size="sm"
              loading={capturingGps}
              leftIcon={<Crosshair size={14} color={palette.accentPrimary} />}
              onPress={() => void handleUseCurrentGps()}
              style={{ alignSelf: 'flex-start', marginBottom: SPACING.md }}
            />

            <View style={styles.twoCol}>
              <View style={{ flex: 1 }}>
                <Controller
                  control={control}
                  name="latitude"
                  render={({ field: { onChange, value } }) => (
                    <FormInput
                      label="Latitude"
                      placeholder="12.971600"
                      keyboardType="numeric"
                      value={value ?? ''}
                      onChangeText={onChange}
                    />
                  )}
                />
              </View>
              <View style={{ flex: 1 }}>
                <Controller
                  control={control}
                  name="longitude"
                  render={({ field: { onChange, value } }) => (
                    <FormInput
                      label="Longitude"
                      placeholder="77.594600"
                      keyboardType="numeric"
                      value={value ?? ''}
                      onChangeText={onChange}
                    />
                  )}
                />
              </View>
            </View>

            <PrimaryButton
              title={editingId ? 'Save Changes' : 'Save Address'}
              loading={saveMutation.isPending}
              onPress={handleSubmit((vals) => saveMutation.mutate(vals))}
            />
          </GlassCard>
        ) : null}

        {addressesQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={20} width="45%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={14} width="90%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="65%" />
          </GlassCard>
        ) : addressesQuery.isError ? (
          <ErrorStateView
            message="Failed to load saved addresses."
            onRetry={() => void addressesQuery.refetch()}
          />
        ) : (addressesQuery.data?.length ?? 0) === 0 ? (
          <EmptyStateView
            icon={<MapPin size={24} color={palette.accentPrimary} />}
            title="No saved delivery addresses"
            description="Add your home or clinic address so checkout and partner selection can locate nearby pharmacies."
            actionLabel="Add Address"
            onAction={() => setShowForm(true)}
          />
        ) : (
          addressesQuery.data?.map((addr) => (
            <GlassCard key={addr.id} elevated={addr.is_default} style={styles.card}>
              <View style={styles.addrHeader}>
                <View style={[styles.addrLabelRow, { flex: 1, minWidth: 0 }]}>
                  <Text
                    numberOfLines={1}
                    style={[styles.addrLabel, { color: palette.textPrimary, flexShrink: 1 }]}
                  >
                    {addr.label}
                  </Text>
                  {addr.is_default ? (
                    <StatusPill label="DEFAULT" tone="success" />
                  ) : null}
                </View>
                <View style={styles.addrActions}>
                  {!addr.is_default ? (
                    <IconButton
                      accessibilityLabel={`Set ${addr.label} as default`}
                      variant="tonal"
                      size="sm"
                      onPress={() => defaultMutation.mutate(addr.id)}
                      icon={<Check size={15} color={palette.accentPrimary} />}
                    />
                  ) : null}
                  <IconButton
                    accessibilityLabel={`Edit ${addr.label}`}
                    variant="glass"
                    size="sm"
                    onPress={() => handleOpenEdit(addr)}
                    icon={<Edit3 size={14} color={palette.textPrimary} />}
                  />
                  <IconButton
                    accessibilityLabel={`Delete ${addr.label}`}
                    variant="destructive"
                    size="sm"
                    onPress={() => setDeletingAddr(addr)}
                    icon={<Trash2 size={15} color={palette.statusDanger} />}
                  />
                </View>
              </View>
              <Text style={[styles.addrBody, { color: palette.textSecondary }]}>
                {addr.recipient_name} · {addr.recipient_phone}
              </Text>
              <Text style={[styles.addrBody, { color: palette.textSecondary }]}>
                {addr.address_line1}
                {addr.address_line2 ? `, ${addr.address_line2}` : ''}
                {addr.landmark ? ` (${addr.landmark})` : ''}
              </Text>
              <Text style={[styles.addrBody, { color: palette.textSecondary }]}>
                {addr.city}, {addr.state} — {addr.postal_code}
              </Text>
              {addr.latitude && addr.longitude ? (
                <Text style={[styles.coordsText, { color: palette.accentText }]}>
                  GPS Pin: {addr.latitude}, {addr.longitude}
                </Text>
              ) : null}
            </GlassCard>
          ))
        )}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(deletingAddr)}
        title="Delete delivery address?"
        description={
          deletingAddr
            ? `Remove "${deletingAddr.label}" (${deletingAddr.address_line1}) from saved addresses?`
            : ''
        }
        confirmLabel="Delete"
        variant="danger"
        loading={deleteMutation.isPending}
        onCancel={() => setDeletingAddr(null)}
        onConfirm={() => {
          if (deletingAddr) deleteMutation.mutate(deletingAddr.id);
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  card: {
    marginBottom: SPACING.md,
  },
  cardTitle: {
    ...TYPOGRAPHY.h2,
    marginBottom: SPACING.md,
  },
  twoCol: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  gpsTitle: {
    ...TYPOGRAPHY.caption,
    marginBottom: SPACING.xs,
  },
  addrHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },
  addrLabelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  addrLabel: {
    ...TYPOGRAPHY.title,
  },
  addrActions: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  iconAction: {
    width: 34,
    height: 34,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  addrBody: {
    ...TYPOGRAPHY.body,
  },
  coordsText: {
    ...TYPOGRAPHY.micro,
    marginTop: 6,
  },
});
