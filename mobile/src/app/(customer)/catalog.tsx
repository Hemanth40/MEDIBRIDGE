import React, { useEffect, useMemo, useState } from 'react';
import {
  FlatList,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { Pill, Plus, Search, ShoppingBag, X } from 'lucide-react-native';
import { medicinesApi } from '../../api/medicinesApi';
import { ordersApi } from '../../api/ordersApi';
import { GlassCard } from '../../components/ui/GlassCard';
import { MedicineThumb } from '../../components/ui/MedicineThumb';
import { IconButton, PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../components/ui/StateViews';
import { StatusPill } from '../../components/ui/StatusPill';
import { useToast } from '../../components/ui/ToastProvider';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { formatINR, getPrimaryMedicineImage } from '../../utils/format';

const DOSAGE_FORMS = [
  'ALL',
  'TABLET',
  'CAPSULE',
  'SYRUP',
  'INJECTION',
  'INHALER',
  'CREAM',
  'DROPS',
  'POWDER',
  'OINTMENT',
  'GEL',
] as const;

export default function CustomerCatalogScreen() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const params = useLocalSearchParams<{ categoryId?: string; focusSearch?: string }>();

  const [query, setQuery] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [categoryId, setCategoryId] = useState<string>(params.categoryId ?? '');
  const [dosageForm, setDosageForm] = useState<string>('ALL');
  const [rxFilter, setRxFilter] = useState<'ALL' | 'OTC' | 'RX'>('ALL');
  const [strengthFilter, setStrengthFilter] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(query.trim());
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: medicinesApi.listCategories,
  });

  const cartQuery = useQuery({
    queryKey: ['customer', 'cart'],
    queryFn: ordersApi.getCart,
  });

  const suggestionsQuery = useQuery({
    queryKey: ['medicines', 'suggestions', debouncedQuery],
    queryFn: () => medicinesApi.suggestMedicines(debouncedQuery),
    enabled: debouncedQuery.length >= 2,
  });

  const medicinesQuery = useInfiniteQuery({
    queryKey: [
      'medicines',
      'search',
      debouncedQuery,
      categoryId,
      dosageForm,
      rxFilter,
      strengthFilter.trim(),
    ],
    initialPageParam: 1,
    queryFn: ({ pageParam }) =>
      medicinesApi.searchMedicines({
        q: debouncedQuery || undefined,
        category_id: categoryId || undefined,
        dosage_form: dosageForm === 'ALL' ? undefined : dosageForm,
        strength: strengthFilter.trim() || undefined,
        rx_required: rxFilter === 'ALL' ? undefined : rxFilter === 'RX',
        page: pageParam,
        limit: 20,
      }),
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce((sum, p) => sum + p.items.length, 0);
      return loaded < lastPage.total ? lastPage.page + 1 : undefined;
    },
  });

  const accumulated = useMemo(
    () => medicinesQuery.data?.pages.flatMap((p) => p.items) ?? [],
    [medicinesQuery.data]
  );

  const totalCount =
    medicinesQuery.data?.pages[medicinesQuery.data.pages.length - 1]?.total ?? 0;

  const addMutation = useMutation({
    mutationFn: (medicineId: string) => ordersApi.addCartItem(medicineId, 1),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'cart'] });
      showSuccess('Added 1 unit to your cart.');
    },
    onError: (err) => showError(err, 'Unable to add medicine.'),
  });

  const cartCount = cartQuery.data?.item_count ?? 0;

  const CartShortcut = (
    <Pressable
      accessibilityLabel="View shopping cart"
      onPress={() => router.push('/(customer)/(tabs)/cart')}
      style={[
        styles.cartBtn,
        {
          backgroundColor: palette.accentSoft,
          borderColor: palette.borderStrong,
        },
      ]}
    >
      <ShoppingBag size={16} color={palette.accentPrimary} />
      <Text style={[styles.cartBtnText, { color: palette.accentText }]}>
        {cartCount > 0 ? `Cart (${cartCount})` : 'Cart'}
      </Text>
    </Pressable>
  );

  return (
    <ScreenBackground withBottomInset>
      <View style={styles.headerArea}>
        <ScreenHeader
          showBack
          backLabel="Home"
          title="Medicine Catalogue"
          rightSlot={CartShortcut}
        />

        <GlassCard padding={SPACING.sm} style={styles.searchCard}>
          <View style={styles.searchRow}>
            <Search size={18} color={palette.textMuted} />
            <TextInput
              autoFocus={params.focusSearch === '1'}
              placeholder="Search brand, generic salt, or manufacturer"
              placeholderTextColor={palette.textMuted}
              value={query}
              onChangeText={setQuery}
              style={[styles.searchInput, { color: palette.textPrimary }]}
              returnKeyType="search"
            />
            {query.length > 0 ? (
              <Pressable onPress={() => setQuery('')} hitSlop={8}>
                <X size={17} color={palette.textMuted} />
              </Pressable>
            ) : null}
          </View>
        </GlassCard>

        {debouncedQuery.length >= 2 && (suggestionsQuery.data?.length ?? 0) > 0 ? (
          <GlassCard padding={SPACING.sm} style={styles.suggestionsCard}>
            <Text style={[styles.suggHeader, { color: palette.textMuted }]}>
              SUGGESTIONS
            </Text>
            {suggestionsQuery.data?.slice(0, 4).map((s) => (
              <Pressable
                key={s.id}
                onPress={() =>
                  router.push({
                    pathname: '/(customer)/medicine/[id]',
                    params: { id: s.id },
                  })
                }
                style={styles.suggRow}
              >
                <Text
                  style={[styles.suggTitle, { color: palette.textPrimary }]}
                  numberOfLines={1}
                >
                  {s.brand_name} · {s.generic_name} ({s.strength})
                </Text>
                <Text style={[styles.suggPrice, { color: palette.accentText }]}>
                  {formatINR(s.selling_price)}
                </Text>
              </Pressable>
            ))}
          </GlassCard>
        ) : null}

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.chipsRow}
        >
          <Pressable
            onPress={() => setCategoryId('')}
            style={[
              styles.chip,
              {
                backgroundColor:
                  categoryId === '' ? palette.accentSoft : palette.surfaceGlass,
                borderColor:
                  categoryId === '' ? palette.borderStrong : palette.borderSubtle,
              },
            ]}
          >
            <Text
              style={[
                styles.chipText,
                {
                  color:
                    categoryId === '' ? palette.accentText : palette.textSecondary,
                },
              ]}
            >
              All Categories
            </Text>
          </Pressable>
          {categoriesQuery.data?.map((cat) => {
            const active = categoryId === cat.id;
            return (
              <Pressable
                key={cat.id}
                onPress={() => setCategoryId(active ? '' : cat.id)}
                style={[
                  styles.chip,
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
                <Text
                  style={[
                    styles.chipText,
                    { color: active ? palette.accentText : palette.textSecondary },
                  ]}
                >
                  {cat.name}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.chipsRow}
        >
          {DOSAGE_FORMS.map((form) => {
            const active = dosageForm === form;
            return (
              <Pressable
                key={form}
                onPress={() => setDosageForm(form)}
                style={[
                  styles.chip,
                  {
                    backgroundColor: active
                      ? palette.accentSoft
                      : palette.surfaceSubtle,
                    borderColor: active
                      ? palette.borderStrong
                      : palette.borderSubtle,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.chipText,
                    { color: active ? palette.accentText : palette.textSecondary },
                  ]}
                >
                  {form}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

        <View style={styles.filterRow}>
          {(['ALL', 'OTC', 'RX'] as const).map((rxOpt) => {
            const active = rxFilter === rxOpt;
            return (
              <Pressable
                key={rxOpt}
                onPress={() => setRxFilter(rxOpt)}
                style={[
                  styles.chip,
                  {
                    backgroundColor: active
                      ? palette.accentSoft
                      : palette.surfaceSubtle,
                    borderColor: active
                      ? palette.borderStrong
                      : palette.borderSubtle,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.chipText,
                    { color: active ? palette.accentText : palette.textSecondary },
                  ]}
                >
                  {rxOpt === 'ALL' ? 'All Rx/OTC' : rxOpt}
                </Text>
              </Pressable>
            );
          })}
          <TextInput
            placeholder="Strength (e.g. 500)"
            placeholderTextColor={palette.textMuted}
            value={strengthFilter}
            onChangeText={setStrengthFilter}
            style={[
              styles.strengthInput,
              {
                color: palette.textPrimary,
                backgroundColor: palette.surfaceInput,
                borderColor: palette.borderSubtle,
              },
            ]}
          />
        </View>
      </View>

      {medicinesQuery.isLoading ? (
        <View style={styles.listPad}>
          {[0, 1, 2].map((i) => (
            <GlassCard key={i} style={styles.medCard}>
              <SkeletonBox height={20} width="65%" style={{ marginBottom: 10 }} />
              <SkeletonBox height={14} width="90%" />
            </GlassCard>
          ))}
        </View>
      ) : medicinesQuery.isError ? (
        <View style={styles.listPad}>
          <ErrorStateView
            message="Could not search medicines."
            onRetry={() => void medicinesQuery.refetch()}
          />
        </View>
      ) : (
        <FlatList
          data={accumulated}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.listPad}
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={medicinesQuery.isRefetching && !medicinesQuery.isFetchingNextPage}
              onRefresh={() => void medicinesQuery.refetch()}
              tintColor={palette.accentPrimary}
              colors={[palette.accentPrimary]}
            />
          }
          ListEmptyComponent={
            <EmptyStateView
              icon={<Pill size={24} color={palette.accentPrimary} />}
              title="No matching medicines found"
              description="Try clearing a filter or searching by generic molecule name."
            />
          }
          renderItem={({ item: med }) => (
            <Pressable
              onPress={() =>
                router.push({
                  pathname: '/(customer)/medicine/[id]',
                  params: { id: med.id },
                })
              }
            >
              <GlassCard padding={SPACING.md} style={styles.medCard}>
                <View style={styles.medRow}>
                  <MedicineThumb
                    imageUrl={getPrimaryMedicineImage(med.images)}
                    size={54}
                    rxRequired={med.rx_required}
                  />
                  <View style={{ flex: 1 }}>
                    <View style={styles.medTop}>
                      <Text
                        style={[styles.medBrand, { color: palette.textPrimary }]}
                        numberOfLines={1}
                      >
                        {med.brand_name}
                      </Text>
                      <StatusPill
                        label={med.rx_required ? 'Rx Required' : 'OTC'}
                        tone={med.rx_required ? 'warning' : 'success'}
                      />
                    </View>
                    <Text
                      style={[styles.medMeta, { color: palette.textSecondary }]}
                      numberOfLines={1}
                    >
                      {med.generic_name} · {med.strength} · {med.dosage_form}
                    </Text>
                    <Text style={[styles.medPack, { color: palette.textMuted }]}>
                      {med.pack_size} ·{' '}
                      {med.in_stock
                        ? `In Hub Stock (${med.hub_available_quantity})`
                        : 'Partner Check Required'}
                    </Text>
                    <Text style={[styles.medPrice, { color: palette.accentText }]}>
                      {formatINR(med.selling_price)}{' '}
                      {med.mrp !== med.selling_price ? (
                        <Text style={[styles.mrpStrike, { color: palette.textMuted }]}>
                          {formatINR(med.mrp)}
                        </Text>
                      ) : null}
                    </Text>
                  </View>

                  <IconButton
                    accessibilityLabel={`Add ${med.brand_name} to cart`}
                    variant="primary"
                    size="md"
                    disabled={addMutation.isPending}
                    onPress={() => addMutation.mutate(med.id)}
                    icon={<Plus size={18} color={palette.accentPrimaryText} />}
                  />
                </View>
              </GlassCard>
            </Pressable>
          )}
          ListFooterComponent={
            medicinesQuery.hasNextPage ? (
              <PrimaryButton
                title={`Load More (${Math.max(0, totalCount - accumulated.length)} remaining)`}
                variant="secondary"
                size="sm"
                loading={medicinesQuery.isFetchingNextPage}
                onPress={() => void medicinesQuery.fetchNextPage()}
                style={{ marginTop: SPACING.sm, alignSelf: 'center' }}
              />
            ) : accumulated.length > 0 ? (
              <Text style={[styles.endNote, { color: palette.textMuted }]}>
                Showing all {accumulated.length} medicines
              </Text>
            ) : undefined
          }
        />
      )}
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  headerArea: { paddingHorizontal: SPACING.lg },
  cartBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  cartBtnText: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  searchCard: { marginBottom: SPACING.sm, borderRadius: RADII.control },
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.xs,
  },
  searchInput: { ...TYPOGRAPHY.body, flex: 1, paddingVertical: 6 },
  suggestionsCard: { marginBottom: SPACING.sm },
  suggHeader: { ...TYPOGRAPHY.micro, marginBottom: 4 },
  suggRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 8,
  },
  suggTitle: { ...TYPOGRAPHY.caption, flex: 1, marginRight: 8 },
  suggPrice: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  chipsRow: { gap: SPACING.sm, paddingVertical: 4 },
  chip: {
    paddingHorizontal: SPACING.md,
    paddingVertical: 7,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  chipText: { ...TYPOGRAPHY.caption, fontWeight: '600' },
  filterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: 4,
    marginBottom: SPACING.sm,
  },
  strengthInput: {
    flex: 1,
    minWidth: 130,
    borderWidth: 1,
    borderRadius: RADII.control,
    paddingHorizontal: SPACING.md,
    paddingVertical: 7,
    ...TYPOGRAPHY.caption,
  },
  listPad: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.xs,
    paddingBottom: SPACING.xxxl,
  },
  medCard: { marginBottom: SPACING.sm },
  medRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md },
  medTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
    marginBottom: 4,
  },
  medBrand: { ...TYPOGRAPHY.title, flex: 1 },
  medMeta: { ...TYPOGRAPHY.caption },
  medPack: { ...TYPOGRAPHY.micro, marginTop: 2 },
  medPrice: { ...TYPOGRAPHY.title, fontWeight: '700', marginTop: 6 },
  mrpStrike: { ...TYPOGRAPHY.caption, textDecorationLine: 'line-through' },
  endNote: {
    ...TYPOGRAPHY.micro,
    textAlign: 'center',
    marginTop: SPACING.sm,
  },
});
