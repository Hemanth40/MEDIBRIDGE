import React, { useMemo, useState } from 'react';
import {
  Image,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  ArrowRight,
  Camera,
  ChevronDown,
  ClipboardCheck,
  MapPin,
  Moon,
  Package,
  Pill,
  Plus,
  Search,
  Sun,
} from 'lucide-react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { customersApi } from '../../../api/customersApi';
import { medicinesApi } from '../../../api/medicinesApi';
import { ordersApi } from '../../../api/ordersApi';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { NotificationBellButton } from '../../../components/ui/NotificationBellButton';
import { IconButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useAuthStore } from '../../../store/authStore';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import {
  formatINR,
  getPrimaryMedicineImage,
  getStatusTone,
  humanizeStatus,
  resolveMediaSource,
} from '../../../utils/format';

const TERMINAL_ORDER_STATUSES = new Set([
  'COMPLETED',
  'CANCELLED',
  'REFUNDED',
  'REJECTED',
]);

function getGreetingPrefix(): string {
  const hr = new Date().getHours();
  if (hr < 12) return 'Good morning';
  if (hr < 17) return 'Good afternoon';
  return 'Good evening';
}

export default function CustomerHomeTab() {
  const { palette, mode, toggleTheme } = useTheme();
  const { user } = useAuthStore();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [selectedCategoryId, setSelectedCategoryId] = useState<string>('ALL');
  const [failedImgUrls, setFailedImgUrls] = useState<Record<string, true>>({});

  const addressesQuery = useQuery({
    queryKey: ['customer', 'addresses'],
    queryFn: customersApi.listAddresses,
  });

  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: medicinesApi.listCategories,
  });

  const medicinesQuery = useQuery({
    queryKey: ['medicines', 'home', selectedCategoryId],
    queryFn: () =>
      medicinesApi.searchMedicines({
        category_id: selectedCategoryId === 'ALL' ? undefined : selectedCategoryId,
        page: 1,
        limit: 20,
      }),
  });

  const ordersQuery = useQuery({
    queryKey: ['customer', 'orders'],
    queryFn: ordersApi.listMyOrders,
  });

  const addMutation = useMutation({
    mutationFn: (medicineId: string) => ordersApi.addCartItem(medicineId, 1),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'cart'] });
      showSuccess('Added 1 unit to your cart.');
    },
    onError: (err) => showError(err, 'Could not add medicine to cart.'),
  });

  const defaultAddr =
    addressesQuery.data?.find((a) => a.is_default) ?? addressesQuery.data?.[0];

  const activeOrder = (ordersQuery.data ?? []).find(
    (o) => !TERMINAL_ORDER_STATUSES.has(o.status)
  );

  const firstName = user?.full_name.split(' ')[0] ?? 'there';
  const medicines = useMemo(
    () => medicinesQuery.data?.items ?? [],
    [medicinesQuery.data?.items]
  );

  const handleRefresh = () => {
    void Promise.all([
      addressesQuery.refetch(),
      categoriesQuery.refetch(),
      medicinesQuery.refetch(),
      ordersQuery.refetch(),
    ]);
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={
          medicinesQuery.isRefetching ||
          categoriesQuery.isRefetching ||
          ordersQuery.isRefetching
        }
        onRefresh={handleRefresh}
      >
        {/* Top Delivery Location & Utility Controls */}
        <View style={styles.topBar}>
          <Pressable
            onPress={() => router.push('/(customer)/addresses')}
            style={styles.locationBtn}
          >
            <MapPin size={16} color={palette.accentPrimary} />
            <Text
              numberOfLines={1}
              style={[styles.locationText, { color: palette.textSecondary }]}
            >
              {defaultAddr
                ? `${defaultAddr.label} · ${defaultAddr.city} ${defaultAddr.postal_code}`
                : 'Select Delivery Address'}
            </Text>
            <ChevronDown size={15} color={palette.textMuted} />
          </Pressable>

          <View style={styles.headerActions}>
            <IconButton
              accessibilityLabel="Toggle theme"
              variant="glass"
              size="md"
              onPress={toggleTheme}
              icon={
                mode === 'dark' ? (
                  <Sun size={17} color={palette.accentPrimary} />
                ) : (
                  <Moon size={17} color={palette.textSecondary} />
                )
              }
            />
            <NotificationBellButton />
          </View>
        </View>

        {/* Warm Editorial Greeting */}
        <Text style={[styles.greetingTitle, { color: palette.textPrimary }]}>
          {getGreetingPrefix()}, {firstName}
        </Text>

        {/* Search Input Trigger */}
        <Pressable
          onPress={() =>
            router.push({
              pathname: '/(customer)/catalog',
              params: { focusSearch: '1' },
            })
          }
          style={[
            styles.searchBar,
            {
              backgroundColor: palette.surfaceGlass,
              borderColor: palette.borderSubtle,
            },
            Platform.OS === 'ios' ? styles.iosShadow : styles.androidShadow,
          ]}
        >
          <Search size={18} color={palette.textMuted} />
          <Text style={[styles.searchPlaceholder, { color: palette.textMuted }]}>
            Search medicines, syrups, health drinks...
          </Text>
        </Pressable>

        {/* Active Live Order Banner when Present */}
        {activeOrder ? (
          <Pressable
            onPress={() =>
              router.push({
                pathname: '/(customer)/order/[id]',
                params: { id: activeOrder.id },
              })
            }
            style={[
              styles.activeOrderCard,
              {
                backgroundColor: palette.surfaceGlass,
                borderColor: palette.borderSubtle,
              },
              Platform.OS === 'ios' ? styles.iosShadow : styles.androidShadow,
            ]}
          >
            <View style={[styles.activeIcon, { backgroundColor: palette.accentSoft }]}>
              <Package size={18} color={palette.accentPrimary} />
            </View>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={[styles.activeTitle, { color: palette.textPrimary }]}>
                Order #{activeOrder.order_number}
              </Text>
              <Text
                numberOfLines={1}
                style={[styles.activeSub, { color: palette.textSecondary }]}
              >
                {activeOrder.fulfilments?.length
                  ? `${activeOrder.fulfilments.length} package(s) · Tap to track`
                  : 'Tap to view verification status'}
              </Text>
            </View>
            <StatusPill
              label={humanizeStatus(activeOrder.status)}
              tone={getStatusTone(activeOrder.status)}
            />
          </Pressable>
        ) : null}

        {/* Deep Botanical Teal Upload Prescription Spotlight */}
        <Pressable
          onPress={() => router.push('/(customer)/prescription-upload')}
          style={({ pressed }) => [
            styles.rxCard,
            {
              borderColor: 'rgba(255, 255, 255, 0.16)',
              opacity: pressed ? 0.94 : 1,
            },
            Platform.OS === 'ios' ? styles.rxShadow : styles.androidShadow,
          ]}
        >
          <LinearGradient
            colors={['#0F5C59', '#004341']}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 1 }}
            style={StyleSheet.absoluteFill}
          />
          <View pointerEvents="none" style={styles.rxSpecularEdge} />
          <View style={styles.rxIconBox}>
            <Camera size={21} color="#FFFFFF" />
          </View>
          <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
            <Text style={styles.rxTitle}>Upload Prescription</Text>
            <Text style={styles.rxSub}>
              Verified safely by licensed Hub pharmacists
            </Text>
          </View>
          <View style={styles.rxArrow}>
            <ArrowRight size={16} color="#FFFFFF" />
          </View>
        </Pressable>

        {/* Compact Action Row */}
        <View style={styles.shortcutRow}>
          <Pressable
            onPress={() => router.push('/(customer)/prescriptions')}
            style={({ pressed }) => [
              styles.shortcutPill,
              {
                backgroundColor: palette.surfaceGlass,
                borderColor: palette.borderSubtle,
                opacity: pressed ? 0.85 : 1,
              },
            ]}
          >
            <ClipboardCheck size={15} color={palette.accentPrimary} />
            <Text
              numberOfLines={1}
              style={[styles.shortcutText, { color: palette.textPrimary, flexShrink: 1 }]}
            >
              My Prescriptions
            </Text>
          </Pressable>
          <Pressable
            onPress={() => router.push('/(customer)/catalog')}
            style={({ pressed }) => [
              styles.shortcutPill,
              {
                backgroundColor: palette.surfaceGlass,
                borderColor: palette.borderSubtle,
                opacity: pressed ? 0.85 : 1,
              },
            ]}
          >
            <Pill size={15} color={palette.secondary} />
            <Text
              numberOfLines={1}
              style={[styles.shortcutText, { color: palette.textPrimary, flexShrink: 1 }]}
            >
              Full Catalogue & Filters
            </Text>
          </Pressable>
        </View>

        {/* Horizontal Category Chips */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.categoryScroll}
        >
          <Pressable
            onPress={() => setSelectedCategoryId('ALL')}
            style={[
              styles.catChip,
              {
                backgroundColor:
                  selectedCategoryId === 'ALL'
                    ? palette.accentPrimary
                    : palette.surfaceGlass,
                borderColor:
                  selectedCategoryId === 'ALL'
                    ? palette.accentPrimary
                    : palette.borderSubtle,
              },
            ]}
          >
            <Text
              style={[
                styles.catChipText,
                {
                  color:
                    selectedCategoryId === 'ALL'
                      ? palette.accentPrimaryText
                      : palette.textSecondary,
                },
              ]}
            >
              All Items
            </Text>
          </Pressable>
          {categoriesQuery.data?.map((cat) => {
            const active = selectedCategoryId === cat.id;
            return (
              <Pressable
                key={cat.id}
                onPress={() => setSelectedCategoryId(cat.id)}
                style={[
                  styles.catChip,
                  {
                    backgroundColor: active
                      ? palette.accentPrimary
                      : palette.surfaceGlass,
                    borderColor: active
                      ? palette.accentPrimary
                      : palette.borderSubtle,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.catChipText,
                    {
                      color: active
                        ? palette.accentPrimaryText
                        : palette.textSecondary,
                    },
                  ]}
                >
                  {cat.name}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

        {/* Section Heading */}
        <View style={styles.sectionHeader}>
          <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
            Medicines & Health Drinks
          </Text>
          <Pressable onPress={() => router.push('/(customer)/catalog')}>
            <Text style={[styles.sectionLink, { color: palette.accentPrimary }]}>
              See all
            </Text>
          </Pressable>
        </View>

        {/* 2-Column Product Cards Grid */}
        {medicinesQuery.isLoading ? (
          <View style={styles.grid}>
            {[0, 1, 2, 3].map((k) => (
              <View
                key={k}
                style={[styles.gridCard, { backgroundColor: palette.surfaceGlass }]}
              >
                <SkeletonBox height={130} style={{ marginBottom: 10 }} />
                <SkeletonBox height={16} width="80%" style={{ marginBottom: 6 }} />
                <SkeletonBox height={14} width="55%" />
              </View>
            ))}
          </View>
        ) : medicinesQuery.isError ? (
          <ErrorStateView
            message="Failed to load medicines catalogue."
            onRetry={() => void medicinesQuery.refetch()}
          />
        ) : medicines.length === 0 ? (
          <EmptyStateView
            icon={<Pill size={24} color={palette.accentPrimary} />}
            title="No items in this category"
            description="Try selecting All Items or searching in the full catalogue."
          />
        ) : (
          <View style={styles.grid}>
            {medicines.map((med) => {
              const imgSource = resolveMediaSource(
                getPrimaryMedicineImage(med.images)
              );
              return (
                <Pressable
                  key={med.id}
                  onPress={() =>
                    router.push({
                      pathname: '/(customer)/medicine/[id]',
                      params: { id: med.id },
                    })
                  }
                  style={[
                    styles.gridCard,
                    {
                      backgroundColor: palette.surfaceGlass,
                      borderColor: palette.borderSubtle,
                    },
                    Platform.OS === 'ios' ? styles.iosShadow : styles.androidShadow,
                  ]}
                >
                  <View
                    style={[
                      styles.thumbStage,
                      { backgroundColor: palette.surfaceLow },
                    ]}
                  >
                    {imgSource && med.images[0]?.image_url && !failedImgUrls[med.images[0].image_url] ? (
                      <Image
                        source={imgSource}
                        style={styles.thumbImg}
                        resizeMode="cover"
                        onError={() =>
                          setFailedImgUrls((prev) => ({
                            ...prev,
                            [med.images[0].image_url]: true,
                          }))
                        }
                      />
                    ) : (
                      <Pill size={30} color={palette.accentPrimary} />
                    )}
                    <View
                      style={[
                        styles.rxTag,
                        {
                          backgroundColor: med.rx_required
                            ? palette.statusWarningSoft
                            : palette.surfaceGlassStrong,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.rxTagText,
                          {
                            color: med.rx_required
                              ? palette.statusWarning
                              : palette.accentPrimary,
                          },
                        ]}
                      >
                        {med.rx_required ? 'Rx' : 'OTC'}
                      </Text>
                    </View>
                  </View>

                  <View style={styles.cardBody}>
                    <Text
                      numberOfLines={2}
                      style={[styles.medName, { color: palette.textPrimary }]}
                    >
                      {med.brand_name}
                    </Text>
                    <Text
                      numberOfLines={1}
                      style={[styles.medMeta, { color: palette.textMuted }]}
                    >
                      {med.strength} · {med.pack_size}
                    </Text>
                  </View>

                  <View style={styles.cardFooter}>
                    <View style={{ minWidth: 0 }}>
                      <Text style={[styles.medPrice, { color: palette.textPrimary }]}>
                        {formatINR(med.selling_price)}
                      </Text>
                      <Text
                        numberOfLines={1}
                        style={[
                          styles.sourceHint,
                          {
                            color: med.in_stock
                              ? palette.statusSuccess
                              : palette.statusWarning,
                          },
                        ]}
                      >
                        {med.in_stock ? 'Hub Ready' : 'Partner Check'}
                      </Text>
                    </View>
                    <IconButton
                      accessibilityLabel={`Add ${med.brand_name} to cart`}
                      variant="primary"
                      size="sm"
                      disabled={addMutation.isPending}
                      onPress={() => addMutation.mutate(med.id)}
                      icon={<Plus size={16} color={palette.accentPrimaryText} />}
                    />
                  </View>
                </Pressable>
              );
            })}
          </View>
        )}
      </KeyboardScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingTop: SPACING.md,
    paddingBottom: SPACING.sm,
    gap: SPACING.sm,
  },
  locationBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flex: 1,
    minWidth: 0,
  },
  locationText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    flexShrink: 1,
  },
  headerActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  circleBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: StyleSheet.hairlineWidth,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iosShadow: {
    shadowColor: '#181C1A',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.06,
    shadowRadius: 8,
  },
  androidShadow: {
    elevation: 2,
  },
  greetingTitle: {
    ...TYPOGRAPHY.display,
    marginBottom: SPACING.md,
  },
  searchBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    borderRadius: RADII.lg,
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: SPACING.lg,
    minHeight: 48,
    marginBottom: SPACING.md,
  },
  searchPlaceholder: {
    ...TYPOGRAPHY.body,
    flex: 1,
  },
  activeOrderCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    borderRadius: RADII.lg,
    borderWidth: StyleSheet.hairlineWidth,
    padding: SPACING.md,
    marginBottom: SPACING.md,
  },
  activeIcon: {
    width: 38,
    height: 38,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  activeTitle: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '700',
  },
  activeSub: {
    ...TYPOGRAPHY.caption,
  },
  rxCard: {
    borderRadius: RADII.lg,
    borderWidth: 1,
    padding: SPACING.lg,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    marginBottom: SPACING.md,
    overflow: 'hidden',
  },
  rxSpecularEdge: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
    backgroundColor: 'rgba(255, 255, 255, 0.24)',
  },
  rxShadow: {
    shadowColor: '#004341',
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.2,
    shadowRadius: 16,
  },
  rxIconBox: {
    width: 42,
    height: 42,
    borderRadius: RADII.control,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    backgroundColor: 'rgba(255, 255, 255, 0.14)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  rxTitle: {
    color: '#FFFFFF',
    ...TYPOGRAPHY.title,
  },
  rxSub: {
    color: 'rgba(255, 255, 255, 0.85)',
    ...TYPOGRAPHY.caption,
  },
  rxArrow: {
    width: 34,
    height: 34,
    borderRadius: 11,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    backgroundColor: 'rgba(255, 255, 255, 0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  shortcutRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.lg,
  },
  shortcutPill: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 40,
    paddingHorizontal: SPACING.sm,
    borderRadius: RADII.control,
    borderWidth: 1,
  },
  shortcutText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  categoryScroll: {
    gap: SPACING.sm,
    paddingBottom: SPACING.md,
  },
  catChip: {
    paddingHorizontal: SPACING.md + 2,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  catChipText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    marginTop: SPACING.xs,
    marginBottom: SPACING.md,
  },
  sectionTitle: {
    ...TYPOGRAPHY.h2,
  },
  sectionLink: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    rowGap: SPACING.md,
  },
  gridCard: {
    width: '48.2%',
    borderRadius: RADII.lg,
    borderWidth: StyleSheet.hairlineWidth,
    padding: SPACING.sm + 2,
    justifyContent: 'space-between',
  },
  thumbStage: {
    width: '100%',
    aspectRatio: 1.05,
    borderRadius: RADII.md,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.sm,
  },
  thumbImg: {
    width: '100%',
    height: '100%',
  },
  rxTag: {
    position: 'absolute',
    top: 7,
    left: 7,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADII.pill,
  },
  rxTagText: {
    fontSize: 10,
    fontWeight: '700',
  },
  cardBody: {
    gap: 2,
    marginBottom: SPACING.sm,
  },
  medName: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '700',
  },
  medMeta: {
    ...TYPOGRAPHY.micro,
    fontWeight: '500',
  },
  cardFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.xs,
  },
  medPrice: {
    ...TYPOGRAPHY.title,
    fontWeight: '700',
  },
  sourceHint: {
    fontSize: 10,
    fontWeight: '600',
  },
  quickAddBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
