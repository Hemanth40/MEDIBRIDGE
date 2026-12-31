import React, { useState } from 'react';
import {
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { AlertCircle, Minus, Pill, Plus, ShoppingBag } from 'lucide-react-native';
import { medicinesApi } from '../../../api/medicinesApi';
import { ordersApi } from '../../../api/ordersApi';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatINR, resolveMediaSource } from '../../../utils/format';

export default function MedicineDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [qty, setQty] = useState(1);
  const [selectedImageIdx, setSelectedImageIdx] = useState(0);
  const [failedUrls, setFailedUrls] = useState<Record<string, true>>({});

  const medQuery = useQuery({
    queryKey: ['medicine', id],
    queryFn: () => medicinesApi.getMedicine(id),
    enabled: Boolean(id),
  });

  const addMutation = useMutation({
    mutationFn: () => ordersApi.addCartItem(id, qty),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['customer', 'cart'] });
      showSuccess(`Added ${qty} × ${medQuery.data?.brand_name ?? 'medicine'} to cart.`);
    },
    onError: (err) => showError(err, 'Unable to add medicine to cart.'),
  });

  const med = medQuery.data;
  const images = med?.images ?? [];
  const activeImg = images[selectedImageIdx] ?? images[0];

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={medQuery.isRefetching}
        onRefresh={() => void medQuery.refetch()}
      >
        <ScreenHeader
          showBack
          backLabel="Catalogue"
          fallbackHref="/(customer)/catalog"
          title={med?.brand_name ?? 'Medicine Details'}
          rightSlot={
            <Pressable
              accessibilityLabel="Open Cart"
              onPress={() => router.push('/(customer)/(tabs)/cart')}
              style={[
                styles.cartPill,
                {
                  backgroundColor: palette.accentSoft,
                  borderColor: palette.borderStrong,
                },
              ]}
            >
              <ShoppingBag size={16} color={palette.accentPrimary} />
              <Text style={[styles.cartText, { color: palette.accentText }]}>Cart</Text>
            </Pressable>
          }
        />

        {medQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={180} style={{ marginBottom: 14 }} />
            <SkeletonBox height={26} width="70%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={18} width="50%" />
          </GlassCard>
        ) : medQuery.isError || !med ? (
          <ErrorStateView
            message="Could not fetch medicine information."
            onRetry={() => void medQuery.refetch()}
          />
        ) : (
          <>
            <GlassCard elevated style={styles.card}>
              {(() => {
                const activeSource = activeImg
                  ? resolveMediaSource(activeImg.image_url)
                  : null;
                if (activeImg && activeSource && !failedUrls[activeImg.image_url]) {
                  return (
                    <View style={styles.heroWrap}>
                      <Image
                        source={activeSource}
                        style={[styles.heroImg, { backgroundColor: palette.surfaceSubtle }]}
                        resizeMode="contain"
                        onError={() =>
                          setFailedUrls((prev) => ({
                            ...prev,
                            [activeImg.image_url]: true,
                          }))
                        }
                      />
                      {images.length > 1 ? (
                        <ScrollView
                          horizontal
                          showsHorizontalScrollIndicator={false}
                          contentContainerStyle={styles.thumbRow}
                        >
                          {images.map((img, idx) => {
                            const thumbSrc = resolveMediaSource(img.image_url);
                            return (
                              <Pressable
                                key={img.id}
                                onPress={() => setSelectedImageIdx(idx)}
                                style={[
                                  styles.thumbBox,
                                  {
                                    borderColor:
                                      idx === selectedImageIdx
                                        ? palette.accentPrimary
                                        : palette.borderSubtle,
                                  },
                                ]}
                              >
                                {thumbSrc && !failedUrls[img.image_url] ? (
                                  <Image
                                    source={thumbSrc}
                                    style={styles.thumbImg}
                                    resizeMode="cover"
                                    onError={() =>
                                      setFailedUrls((prev) => ({
                                        ...prev,
                                        [img.image_url]: true,
                                      }))
                                    }
                                  />
                                ) : (
                                  <Pill size={18} color={palette.accentPrimary} />
                                )}
                              </Pressable>
                            );
                          })}
                        </ScrollView>
                      ) : null}
                    </View>
                  );
                }
                return (
                  <View
                    style={[styles.placeholderHero, { backgroundColor: palette.accentSoft }]}
                  >
                    <Pill size={38} color={palette.accentPrimary} />
                  </View>
                );
              })()}

              <View style={styles.badgesRow}>
                <StatusPill
                  label={med.rx_required ? 'Prescription Required' : 'Over The Counter'}
                  tone={med.rx_required ? 'warning' : 'success'}
                />
                <StatusPill
                  label={
                    med.in_stock
                      ? `Hub Stock: ${med.hub_available_quantity}`
                      : 'Partner Sourcing Check'
                  }
                  tone={med.in_stock ? 'info' : 'neutral'}
                />
              </View>

              <Text style={[styles.brand, { color: palette.textPrimary }]}>
                {med.brand_name}
              </Text>
              <Text style={[styles.generic, { color: palette.textSecondary }]}>
                {med.generic_name} · {med.strength} · {med.dosage_form}
              </Text>
              <Text style={[styles.pack, { color: palette.textMuted }]}>
                {med.pack_size} · Schedule {med.schedule_class} · {med.manufacturer}
              </Text>

              <View style={styles.priceRow}>
                <Text style={[styles.price, { color: palette.accentText }]}>
                  {formatINR(med.selling_price)}
                </Text>
                {med.mrp !== med.selling_price ? (
                  <Text style={[styles.mrp, { color: palette.textMuted }]}>
                    MRP {formatINR(med.mrp)}
                  </Text>
                ) : null}
              </View>
            </GlassCard>

            {med.rx_required ? (
              <GlassCard style={styles.card}>
                <View style={styles.warnRow}>
                  <AlertCircle size={18} color={palette.statusWarning} />
                  <Text style={[styles.warnText, { color: palette.textSecondary }]}>
                    This schedule-{med.schedule_class} medicine requires a pharmacist-verified prescription before stock allocation and dispatch.
                  </Text>
                </View>
              </GlassCard>
            ) : null}

            <GlassCard style={styles.card}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Composition & Clinical Info
              </Text>
              {med.ingredients.length > 0 ? (
                med.ingredients.map((ing) => (
                  <View key={ing.id} style={styles.ingRow}>
                    <Text style={[styles.ingName, { color: palette.textPrimary }]}>
                      {ing.ingredient_name}
                      {ing.is_primary ? ' (Primary)' : ''}
                    </Text>
                    <Text style={[styles.ingVal, { color: palette.accentText }]}>
                      {ing.strength_value}
                    </Text>
                  </View>
                ))
              ) : (
                <Text style={[styles.desc, { color: palette.textSecondary }]}>
                  {med.generic_name} ({med.strength})
                </Text>
              )}
              {med.description ? (
                <Text style={[styles.desc, { color: palette.textSecondary }]}>
                  {med.description}
                </Text>
              ) : null}
              {med.storage_instructions ? (
                <Text style={[styles.storage, { color: palette.textMuted }]}>
                  Storage: {med.storage_instructions}
                </Text>
              ) : null}
            </GlassCard>

            <GlassCard elevated style={styles.card}>
              <View style={styles.qtyRow}>
                <Text style={[styles.qtyLabel, { color: palette.textPrimary }]}>
                  Quantity
                </Text>
                <View style={styles.stepper}>
                  <Pressable
                    onPress={() => setQty((q) => Math.max(1, q - 1))}
                    style={[
                      styles.stepBtn,
                      {
                        backgroundColor: palette.surfaceSubtle,
                        borderColor: palette.borderSubtle,
                      },
                    ]}
                  >
                    <Minus size={16} color={palette.textPrimary} />
                  </Pressable>
                  <Text style={[styles.qtyVal, { color: palette.textPrimary }]}>
                    {qty}
                  </Text>
                  <Pressable
                    onPress={() => setQty((q) => Math.min(20, q + 1))}
                    style={[
                      styles.stepBtn,
                      {
                        backgroundColor: palette.accentSoft,
                        borderColor: palette.borderStrong,
                      },
                    ]}
                  >
                    <Plus size={16} color={palette.accentPrimary} />
                  </Pressable>
                </View>
              </View>

              <PrimaryButton
                title={`Add to Cart · ${formatINR(Number(med.selling_price) * qty)}`}
                size="lg"
                loading={addMutation.isPending}
                onPress={() => addMutation.mutate()}
              />
            </GlassCard>
          </>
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
  cartPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  cartText: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  card: { marginBottom: SPACING.md },
  heroWrap: { marginBottom: SPACING.md },
  heroImg: {
    width: '100%',
    height: 180,
    borderRadius: RADII.md,
  },
  thumbRow: {
    gap: SPACING.sm,
    marginTop: SPACING.sm,
  },
  thumbBox: {
    width: 54,
    height: 54,
    borderRadius: RADII.sm,
    borderWidth: 1.5,
    overflow: 'hidden',
  },
  thumbImg: { width: '100%', height: '100%' },
  placeholderHero: {
    height: 110,
    borderRadius: RADII.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SPACING.md,
  },
  badgesRow: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.sm, marginBottom: SPACING.md },
  brand: { ...TYPOGRAPHY.display },
  generic: { ...TYPOGRAPHY.title, marginTop: 4 },
  pack: { ...TYPOGRAPHY.caption, marginTop: 4 },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 10,
    marginTop: SPACING.md,
  },
  price: { ...TYPOGRAPHY.display },
  mrp: { ...TYPOGRAPHY.body, textDecorationLine: 'line-through' },
  warnRow: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  warnText: { ...TYPOGRAPHY.caption, flex: 1 },
  sectionTitle: { ...TYPOGRAPHY.h2, marginBottom: SPACING.sm },
  ingRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 6,
  },
  ingName: { ...TYPOGRAPHY.bodyMedium },
  ingVal: { ...TYPOGRAPHY.bodyMedium, fontWeight: '700' },
  desc: { ...TYPOGRAPHY.body, marginTop: SPACING.sm },
  storage: { ...TYPOGRAPHY.caption, marginTop: SPACING.sm },
  qtyRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SPACING.md,
  },
  qtyLabel: { ...TYPOGRAPHY.title },
  stepper: { flexDirection: 'row', alignItems: 'center', gap: SPACING.md },
  stepBtn: {
    width: 36,
    height: 36,
    borderRadius: RADII.sm,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  qtyVal: { ...TYPOGRAPHY.h2, minWidth: 24, textAlign: 'center' },
});
