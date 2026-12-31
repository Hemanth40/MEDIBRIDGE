import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as Location from 'expo-location';
import { router } from 'expo-router';
import { ArrowLeft, Building2, Bike, MapPin, User } from 'lucide-react-native';
import { authApi, RegisterPayload } from '../../api/authApi';
import { ApiError } from '../../api/client';
import { FormInput } from '../../components/ui/FormInput';
import { GlassCard } from '../../components/ui/GlassCard';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { RegisterFormValues, registerSchema } from '../../features/auth/schemas';
import { getHomeRouteForRole, useAuthStore } from '../../store/authStore';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { useSafeBack } from '../../utils/navigation';

const ROLE_OPTIONS = [
  { id: 'CUSTOMER' as const, label: 'Customer', Icon: User },
  { id: 'PARTNER_PHARMACY' as const, label: 'Partner Shop', Icon: Building2 },
  { id: 'DELIVERY_PARTNER' as const, label: 'Delivery', Icon: Bike },
];

export default function RegisterScreen() {
  const { palette } = useTheme();
  const setSession = useAuthStore((s) => s.setSession);
  const safeBack = useSafeBack('/(auth)/login');
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      role: 'CUSTOMER',
      full_name: '',
      email: '',
      phone: '',
      password: '',
      vehicle_type: 'SCOOTER',
      latitude: '12.971600',
      longitude: '77.594600',
    },
  });

  const selectedRole = useWatch({ control, name: 'role' });
  const selectedVehicle = useWatch({ control, name: 'vehicle_type' });
  const [locLoading, setLocLoading] = useState(false);

  const capturePartnerGps = async () => {
    setServerError(null);
    setLocLoading(true);
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== 'granted') {
        setServerError('Location permission denied. Enter shop latitude & longitude manually.');
        return;
      }
      const pos = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      setValue('latitude', pos.coords.latitude.toFixed(6));
      setValue('longitude', pos.coords.longitude.toFixed(6));
    } catch {
      setServerError('Unable to fetch GPS right now. Enter coordinates manually.');
    } finally {
      setLocLoading(false);
    }
  };

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    const payload: RegisterPayload = {
      email: values.email.trim(),
      phone: values.phone.trim(),
      full_name: values.full_name.trim(),
      password: values.password,
      role: values.role,
      device_info: `${Platform.OS}-medibridge`,
    };

    if (values.role === 'PARTNER_PHARMACY') {
      payload.partner_details = {
        pharmacy_name: values.pharmacy_name!.trim(),
        legal_entity_name: values.legal_entity_name!.trim(),
        drug_license_number: values.drug_license_number!.trim(),
        gst_number: values.gst_number?.trim() || undefined,
        address_line1: values.address_line1!.trim(),
        city: values.city!.trim(),
        state: values.state!.trim(),
        postal_code: values.postal_code!.trim(),
        latitude: values.latitude?.trim() || '12.971600',
        longitude: values.longitude?.trim() || '77.594600',
      };
    } else if (values.role === 'DELIVERY_PARTNER') {
      payload.delivery_details = {
        vehicle_type: values.vehicle_type || 'SCOOTER',
        vehicle_registration: values.vehicle_registration!.trim(),
        driving_license_number: values.driving_license_number!.trim(),
      };
    }

    try {
      const response = await authApi.register(payload);
      await setSession(response);
      router.replace(getHomeRouteForRole(response.user.active_role) as never);
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError('Registration failed. Please check your network connection.');
      }
    }
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={styles.container}
          keyboardShouldPersistTaps="handled"
        >
          <Pressable
            onPress={safeBack}
            style={styles.backBtn}
            hitSlop={10}
          >
            <ArrowLeft size={20} color={palette.textPrimary} />
            <Text style={[styles.backText, { color: palette.textSecondary }]}>
              Back
            </Text>
          </Pressable>

          <Text style={[styles.heading, { color: palette.textPrimary }]}>
            Create Account
          </Text>
          <Text style={[styles.subheading, { color: palette.textSecondary }]}>
            Select your account role. Partner pharmacies and delivery riders require
            administrator verification before handling live orders.
          </Text>

          <View style={styles.roleRow}>
            {ROLE_OPTIONS.map(({ id, label, Icon }) => {
              const active = selectedRole === id;
              return (
                <Pressable
                  key={id}
                  onPress={() => setValue('role', id)}
                  style={[
                    styles.roleChip,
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
                  <Icon
                    size={16}
                    color={active ? palette.accentPrimary : palette.textSecondary}
                  />
                  <Text
                    numberOfLines={1}
                    style={[
                      styles.roleLabel,
                      {
                        flexShrink: 1,
                        color: active
                          ? palette.accentPrimary
                          : palette.textSecondary,
                      },
                    ]}
                  >
                    {label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <GlassCard elevated>
            {serverError ? (
              <View
                style={[
                  styles.errorBox,
                  {
                    backgroundColor: palette.statusDangerSoft,
                    borderColor: palette.statusDanger,
                  },
                ]}
              >
                <Text style={[styles.errorText, { color: palette.statusDanger }]}>
                  {serverError}
                </Text>
              </View>
            ) : null}

            <Controller
              control={control}
              name="full_name"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Full Name"
                  placeholder="Hemanth Kumar"
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.full_name?.message}
                />
              )}
            />

            <Controller
              control={control}
              name="email"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Email Address"
                  placeholder="name@example.com"
                  autoCapitalize="none"
                  keyboardType="email-address"
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.email?.message}
                />
              )}
            />

            <Controller
              control={control}
              name="phone"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Phone Number"
                  placeholder="+919876543210"
                  keyboardType="phone-pad"
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.phone?.message}
                />
              )}
            />

            <Controller
              control={control}
              name="password"
              render={({ field: { onChange, onBlur, value } }) => (
                <FormInput
                  label="Password"
                  placeholder="Create a strong password"
                  helperText="Minimum 8 characters with letters and digits"
                  isPassword
                  onBlur={onBlur}
                  onChangeText={onChange}
                  value={value}
                  error={errors.password?.message}
                />
              )}
            />

            {selectedRole === 'PARTNER_PHARMACY' ? (
              <View style={styles.sectionBlock}>
                <Text style={[styles.sectionTitle, { color: palette.accentPrimary }]}>
                  Pharmacy Licensing & Location
                </Text>
                <Controller
                  control={control}
                  name="pharmacy_name"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Pharmacy Display Name"
                      placeholder="Sri Ganesh Medicals"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.pharmacy_name?.message}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="legal_entity_name"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Registered Legal Entity"
                      placeholder="Sri Ganesh Healthcare LLP"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.legal_entity_name?.message}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="drug_license_number"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Drug License Number"
                      placeholder="KA-BLR-DL-2026-101"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.drug_license_number?.message}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="gst_number"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="GST Number (Optional)"
                      placeholder="29ABCDE1234F1Z5"
                      autoCapitalize="characters"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="address_line1"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Street Address"
                      placeholder="42 MG Road"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.address_line1?.message}
                    />
                  )}
                />
                <View style={styles.twoCol}>
                  <View style={styles.col}>
                    <Controller
                      control={control}
                      name="city"
                      render={({ field: { onChange, onBlur, value } }) => (
                        <FormInput
                          label="City"
                          placeholder="Bengaluru"
                          onBlur={onBlur}
                          onChangeText={onChange}
                          value={value ?? ''}
                          error={errors.city?.message}
                        />
                      )}
                    />
                  </View>
                  <View style={styles.col}>
                    <Controller
                      control={control}
                      name="postal_code"
                      render={({ field: { onChange, onBlur, value } }) => (
                        <FormInput
                          label="Postal Code"
                          placeholder="560001"
                          onBlur={onBlur}
                          onChangeText={onChange}
                          value={value ?? ''}
                          error={errors.postal_code?.message}
                        />
                      )}
                    />
                  </View>
                </View>
                <Controller
                  control={control}
                  name="state"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="State"
                      placeholder="Karnataka"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.state?.message}
                    />
                  )}
                />
                <PrimaryButton
                  title="Capture Shop GPS Coordinates"
                  variant="secondary"
                  size="sm"
                  loading={locLoading}
                  leftIcon={<MapPin size={15} color={palette.accentPrimary} />}
                  onPress={capturePartnerGps}
                  style={{ marginBottom: SPACING.sm }}
                />
                <View style={styles.twoCol}>
                  <View style={styles.col}>
                    <Controller
                      control={control}
                      name="latitude"
                      render={({ field: { onChange, onBlur, value } }) => (
                        <FormInput
                          label="Latitude"
                          keyboardType="decimal-pad"
                          onBlur={onBlur}
                          onChangeText={onChange}
                          value={value ?? ''}
                          error={errors.latitude?.message}
                        />
                      )}
                    />
                  </View>
                  <View style={styles.col}>
                    <Controller
                      control={control}
                      name="longitude"
                      render={({ field: { onChange, onBlur, value } }) => (
                        <FormInput
                          label="Longitude"
                          keyboardType="decimal-pad"
                          onBlur={onBlur}
                          onChangeText={onChange}
                          value={value ?? ''}
                          error={errors.longitude?.message}
                        />
                      )}
                    />
                  </View>
                </View>
              </View>
            ) : null}

            {selectedRole === 'DELIVERY_PARTNER' ? (
              <View style={styles.sectionBlock}>
                <Text style={[styles.sectionTitle, { color: palette.accentPrimary }]}>
                  Vehicle & License Verification
                </Text>
                <View style={styles.vehicleRow}>
                  {(['BIKE', 'SCOOTER', 'EV', 'CAR'] as const).map((veh) => (
                    <Pressable
                      key={veh}
                      onPress={() => setValue('vehicle_type', veh)}
                      style={[
                        styles.vehChip,
                        {
                          backgroundColor:
                            selectedVehicle === veh
                              ? palette.accentSoft
                              : palette.surfaceSubtle,
                          borderColor:
                            selectedVehicle === veh
                              ? palette.borderStrong
                              : palette.borderSubtle,
                        },
                      ]}
                    >
                      <Text
                        style={{
                          ...TYPOGRAPHY.caption,
                          color:
                            selectedVehicle === veh
                              ? palette.accentPrimary
                              : palette.textSecondary,
                        }}
                      >
                        {veh}
                      </Text>
                    </Pressable>
                  ))}
                </View>
                <Controller
                  control={control}
                  name="vehicle_registration"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Vehicle Registration"
                      placeholder="KA01AB1234"
                      autoCapitalize="characters"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.vehicle_registration?.message}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="driving_license_number"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <FormInput
                      label="Driving License Number"
                      placeholder="KA012026000999"
                      autoCapitalize="characters"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value ?? ''}
                      error={errors.driving_license_number?.message}
                    />
                  )}
                />
              </View>
            ) : null}

            <PrimaryButton
              title="Create Account"
              size="lg"
              loading={isSubmitting}
              onPress={handleSubmit(onSubmit)}
            />
          </GlassCard>

          <Pressable
            onPress={() => router.replace('/(auth)/login')}
            style={{ alignItems: 'center', marginTop: SPACING.lg, paddingVertical: SPACING.sm }}
          >
            <Text style={{ ...TYPOGRAPHY.body, color: palette.textSecondary }}>
              Already have an account?{' '}
              <Text style={{ color: palette.accentText, fontWeight: '700' }}>
                Sign In
              </Text>
            </Text>
          </Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  backBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingVertical: SPACING.md,
    alignSelf: 'flex-start',
  },
  backText: {
    ...TYPOGRAPHY.bodyMedium,
  },
  heading: {
    ...TYPOGRAPHY.h1,
    marginBottom: 6,
  },
  subheading: {
    ...TYPOGRAPHY.body,
    marginBottom: SPACING.lg,
  },
  roleRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginBottom: SPACING.lg,
  },
  roleChip: {
    flex: 1,
    minWidth: 96,
    minHeight: 46,
    borderRadius: RADII.md,
    borderWidth: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
    paddingHorizontal: SPACING.xs + 2,
  },
  roleLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  sectionBlock: {
    marginTop: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  sectionTitle: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    marginBottom: SPACING.sm,
    textTransform: 'uppercase',
  },
  twoCol: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  col: {
    flex: 1,
  },
  vehicleRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  vehChip: {
    flex: 1,
    minWidth: 68,
    paddingVertical: 10,
    borderRadius: RADII.sm,
    borderWidth: 1,
    alignItems: 'center',
  },
  errorBox: {
    borderWidth: 1,
    borderRadius: 12,
    padding: SPACING.md,
    marginBottom: SPACING.md,
  },
  errorText: {
    ...TYPOGRAPHY.caption,
  },
});
