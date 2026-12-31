import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  ArrowRight,
  FileWarning,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
  Trash2,
} from 'lucide-react-native';
import { ordersApi } from '../../../api/ordersApi';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { MedicineThumb } from '../../../components/ui/MedicineThumb';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { CartItem } from '../../../types/commerce';
import { formatINR } from '../../../utils/format';

export default function CustomerCartTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const [removingItem, setRemovingItem] = useState<CartItem | null>(null);

  const cartQuery = useQuery({
    queryKey: ['customer', 'cart'],
    queryFn: ordersApi.getCart,
  });

  const updateMutation = useMutation({
    mutationFn: ({ itemId, qty }: { itemId: string; qty: number }) =>
      ordersApi.updateCartItem(itemId, qty),
    onSuccess: (updated) => {
      queryClient.setQueryData(['customer', 'cart'], updated);
    },
    onError: (err) => showError(err, 'Unable to update item quantity.'),
  });

  const removeMutation = useMutation({
    mutationFn: (itemId: string) => ordersApi.removeCartItem(itemId),
    onSuccess: (updated) => {
      queryClient.setQueryData(['customer', 'cart'], updated);
      setRemovingItem(null);
      showSuccess('Item removed from cart.');
    },
    onError: (err) => showError(err, 'Unable to remove item from cart.'),
  });

  const cart = cartQuery.data;
  const subtotalNum = Number.parseFloat(cart?.subtotal_amount ?? '0') || 0;
  const thresholdNum = Number.parseFloat(cart?.free_delivery_threshold ?? '0') || 0;
  const remainingForFree = Math.max(0, thresholdNum - subtotalNum);

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={cartQuery.isRefetching}
        onRefresh={() => void cartQuery.refetch()}
      >
        <ScreenHeader
          title={cart && cart.item_count > 0 ? `My Cart (${cart.item_count})` : 'My Cart'}
          subtitle="Quantities are checked across central hub & verified partners"
          showBell
        />

        {cartQuery.isLoading ? (
          <GlassCard style={styles.card}>
            <SkeletonBox height={20} width="55%" style={{ marginBottom: 10 }} />
            <SkeletonBox height={14} width="80%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={46} />
          </GlassCard>
        ) : cartQuery.isError ? (
          <ErrorStateView
            message="Failed to load your medicine cart."
            onRetry={() => void cartQuery.refetch()}
          />
        ) : !cart || cart.items.length === 0 ? (
          <EmptyStateView
            icon={<ShoppingBag size={24} color={palette.accentPrimary} />}
            title="Your cart is empty"
            description="Search medicines by generic salt, brand or category and add what you need."
            actionLabel="Browse Catalogue"
            onAction={() => router.push('/(customer)/catalog')}
          />
        ) : (
          <>
            {cart.requires_prescription ? (
              <GlassCard style={styles.card}>
                <View style={styles.warnRow}>
                  <FileWarning size={18} color={palette.statusWarning} />
                  <Text style={[styles.warnText, { color: palette.textSecondary }]}>
                    This cart contains prescription-only (Rx) medicine. You can attach an approved prescription at checkout.
                  </Text>
                </View>
              </GlassCard>
            ) : null}

            {thresholdNum > 0 ? (
              <GlassCard padding={SPACING.md} style={styles.card}>
                <View style={styles.warnRow}>
                  <Sparkles size={16} color={palette.accentPrimary} />
                  <Text style={[styles.warnText, { color: palette.textPrimary }]}>
                    {remainingForFree <= 0
                      ? 'Free standard delivery unlocked on this order.'
                      : `Add ${formatINR(remainingForFree)} more to unlock free delivery.`}
                  </Text>
                </View>
              </GlassCard>
            ) : null}

            {cart.items.map((item) => (
              <GlassCard key={item.id} padding={SPACING.md} style={styles.card}>
                <View style={styles.itemRow}>
                  <MedicineThumb
                    imageUrl={item.image_url}
                    size={54}
                    rxRequired={item.rx_required}
                  />
                  <View style={{ flex: 1 }}>
                    <View style={styles.itemTop}>
                      <View style={{ flex: 1 }}>
                        <Text
                          style={[styles.itemName, { color: palette.textPrimary }]}
                          numberOfLines={1}
                        >
                          {item.brand_name}
                        </Text>
                        <Text style={[styles.itemMeta, { color: palette.textSecondary }]}>
                          {item.generic_name} · {item.strength} · {item.pack_size}
                        </Text>
                      </View>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`Remove ${item.brand_name}`}
                        onPress={() => setRemovingItem(item)}
                        hitSlop={10}
                      >
                        <Trash2 size={17} color={palette.statusDanger} />
                      </Pressable>
                    </View>

                    <View style={styles.badgeLine}>
                      {item.rx_required ? (
                        <StatusPill label="Rx Required" tone="warning" />
                      ) : (
                        <StatusPill label="OTC" tone="success" />
                      )}
                      <Text style={[styles.unitPrice, { color: palette.textMuted }]}>
                        {formatINR(item.unit_price)} each
                      </Text>
                    </View>

                    <View style={styles.itemBottom}>
                      <Text style={[styles.lineTotal, { color: palette.accentText }]}>
                        {formatINR(item.line_total)}
                      </Text>
                      <View style={styles.stepper}>
                        <Pressable
                          accessibilityRole="button"
                          accessibilityLabel={`Decrease ${item.brand_name} quantity`}
                          disabled={updateMutation.isPending}
                          onPress={() => {
                            if (item.quantity <= 1) {
                              setRemovingItem(item);
                            } else {
                              updateMutation.mutate({
                                itemId: item.id,
                                qty: item.quantity - 1,
                              });
                            }
                          }}
                          style={[
                            styles.stepBtn,
                            {
                              backgroundColor: palette.surfaceSubtle,
                              borderColor: palette.borderSubtle,
                            },
                          ]}
                        >
                          <Minus size={15} color={palette.textPrimary} />
                        </Pressable>
                        <Text style={[styles.qtyText, { color: palette.textPrimary }]}>
                          {item.quantity}
                        </Text>
                        <Pressable
                          accessibilityRole="button"
                          accessibilityLabel={`Increase ${item.brand_name} quantity`}
                          disabled={updateMutation.isPending || item.quantity >= 50}
                          onPress={() =>
                            updateMutation.mutate({
                              itemId: item.id,
                              qty: item.quantity + 1,
                            })
                          }
                          style={[
                            styles.stepBtn,
                            {
                              backgroundColor: palette.accentSoft,
                              borderColor: palette.borderStrong,
                            },
                          ]}
                        >
                          <Plus size={15} color={palette.accentPrimary} />
                        </Pressable>
                      </View>
                    </View>
                  </View>
                </View>
              </GlassCard>
            ))}

            <GlassCard elevated style={styles.card}>
              <View style={styles.summaryRow}>
                <Text style={[styles.sumLabel, { color: palette.textSecondary }]}>
                  Items ({cart.item_count})
                </Text>
                <Text style={[styles.sumVal, { color: palette.textPrimary }]}>
                  {formatINR(cart.subtotal_amount)}
                </Text>
              </View>
              <View style={styles.summaryRow}>
                <Text style={[styles.sumLabel, { color: palette.textSecondary }]}>
                  Delivery Fee
                </Text>
                <Text
                  style={[
                    styles.sumVal,
                    {
                      color:
                        Number.parseFloat(cart.delivery_fee) === 0
                          ? palette.statusSuccess
                          : palette.textPrimary,
                    },
                  ]}
                >
                  {Number.parseFloat(cart.delivery_fee) === 0
                    ? 'FREE'
                    : formatINR(cart.delivery_fee)}
                </Text>
              </View>
              <View style={[styles.divider, { backgroundColor: palette.borderSubtle }]} />
              <View style={styles.summaryRow}>
                <Text style={[styles.totalLabel, { color: palette.textPrimary }]}>
                  Payable Total
                </Text>
                <Text style={[styles.totalVal, { color: palette.accentText }]}>
                  {formatINR(cart.total_amount)}
                </Text>
              </View>

              <PrimaryButton
                title="Proceed to Checkout"
                size="lg"
                onPress={() => router.push('/(customer)/checkout')}
                rightIcon={<ArrowRight size={18} color={palette.accentPrimaryText} />}
                style={{ marginTop: SPACING.md }}
              />
            </GlassCard>
          </>
        )}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(removingItem)}
        title="Remove medicine from cart?"
        description={
          removingItem
            ? `Remove ${removingItem.brand_name} (${removingItem.strength}) from your shopping cart?`
            : ''
        }
        confirmLabel="Remove"
        variant="danger"
        loading={removeMutation.isPending}
        onCancel={() => setRemovingItem(null)}
        onConfirm={() => {
          if (removingItem) removeMutation.mutate(removingItem.id);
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
  warnRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  warnText: {
    ...TYPOGRAPHY.caption,
    flex: 1,
  },
  itemRow: {
    flexDirection: 'row',
    gap: SPACING.md,
  },
  itemTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: SPACING.sm,
  },
  itemName: {
    ...TYPOGRAPHY.title,
  },
  itemMeta: {
    ...TYPOGRAPHY.caption,
    marginTop: 2,
  },
  badgeLine: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    marginTop: SPACING.xs,
  },
  unitPrice: {
    ...TYPOGRAPHY.micro,
  },
  itemBottom: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: SPACING.sm,
  },
  lineTotal: {
    ...TYPOGRAPHY.h2,
  },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
  },
  stepBtn: {
    width: 34,
    height: 34,
    borderRadius: RADII.sm,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  qtyText: {
    ...TYPOGRAPHY.title,
    minWidth: 22,
    textAlign: 'center',
  },
  summaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: SPACING.sm,
  },
  sumLabel: {
    ...TYPOGRAPHY.body,
  },
  sumVal: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '600',
  },
  divider: {
    height: 1,
    marginVertical: SPACING.sm,
  },
  totalLabel: {
    ...TYPOGRAPHY.h2,
  },
  totalVal: {
    ...TYPOGRAPHY.h1,
  },
});
