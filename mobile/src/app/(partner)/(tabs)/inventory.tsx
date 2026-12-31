import React, { useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Edit3, Package, Plus, Search } from 'lucide-react-native';
import { medicinesApi } from '../../../api/medicinesApi';
import { partnerApi } from '../../../api/partnerApi';
import {
  buildMedicinePayloadFromDraft,
  createInitialMedicineDraft,
  MedicineDraftFields,
  MedicineDraftState,
} from '../../../components/inventory/MedicineDraftFields';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { MedicineThumb } from '../../../components/ui/MedicineThumb';
import { PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SegmentedControl } from '../../../components/ui/SegmentedControl';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { PartnerInventoryItem } from '../../../types/partner';
import {
  formatDateTime,
  formatINR,
  getPrimaryMedicineImage,
} from '../../../utils/format';

export default function PartnerInventoryTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<'BATCHES' | 'MOVEMENTS'>('BATCHES');
  const [searchQuery, setSearchQuery] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [addCreateNewMed, setAddCreateNewMed] = useState(false);
  const [medDraft, setMedDraft] = useState<MedicineDraftState>(() =>
    createInitialMedicineDraft()
  );
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [selectedMedId, setSelectedMedId] = useState('');
  const [batchNo, setBatchNo] = useState('');
  const [expiryDate, setExpiryDate] = useState('2028-06-30');
  const [qty, setQty] = useState('20');
  const [price, setPrice] = useState('55.00');

  const [editingItem, setEditingItem] = useState<PartnerInventoryItem | null>(null);
  const [editQty, setEditQty] = useState('');
  const [editPrice, setEditPrice] = useState('');

  const invQuery = useQuery({
    queryKey: ['partner', 'inventory'],
    queryFn: partnerApi.listInventory,
  });
  const profileQuery = useQuery({
    queryKey: ['partner', 'profile'],
    queryFn: partnerApi.getProfile,
  });
  const movementsQuery = useQuery({
    queryKey: ['partner', 'movements'],
    queryFn: () => partnerApi.listMovements(40),
  });
  const medsQuery = useQuery({
    queryKey: ['catalogue', 'all-for-partner'],
    queryFn: () => medicinesApi.searchMedicines({ limit: 100 }),
  });
  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: medicinesApi.listCategories,
  });

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['partner', 'inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'movements'] }),
      queryClient.invalidateQueries({ queryKey: ['partner', 'dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['catalogue', 'all-for-partner'] }),
      queryClient.invalidateQueries({ queryKey: ['medicines'] }),
      queryClient.invalidateQueries({ queryKey: ['categories'] }),
    ]);
  };

  const validatePartnerBatchInputs = (fallbackPrice?: string) => {
    const batchClean = batchNo.trim();
    const expClean = expiryDate.trim();
    if (batchClean.length < 2) {
      throw new Error('Enter a valid batch number (at least 2 characters).');
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(expClean)) {
      throw new Error('Enter expiry date as YYYY-MM-DD.');
    }
    if (expClean <= new Date().toISOString().slice(0, 10)) {
      throw new Error('Expiry date must be in the future.');
    }
    const parsedQty = Number.parseInt(qty, 10);
    if (Number.isNaN(parsedQty) || parsedQty < 1 || parsedQty > 100000) {
      throw new Error('Quantity must be between 1 and 100000.');
    }
    const rawPrice = price.trim() || fallbackPrice || '0.00';
    if (!/^\d+(?:\.\d+)?$/.test(rawPrice) || Number(rawPrice) < 0) {
      throw new Error('Enter a valid non-negative partner price.');
    }
    return {
      batch_number: batchClean,
      expiry_date: expClean,
      quantity: parsedQty,
      partner_price: rawPrice,
    };
  };

  const addMutation = useMutation({
    mutationFn: async () => {
      const validated = validatePartnerBatchInputs();
      return partnerApi.addInventory({
        medicine_id: chosenMed,
        ...validated,
      });
    },
    onSuccess: async (item) => {
      await refreshAll();
      setShowAdd(false);
      setBatchNo('');
      showSuccess(`Added ${item.brand_name} (${item.batch_number}).`);
    },
    onError: (err) => showError(err, 'Unable to add partner stock batch.'),
  });

  const addWithNewMedMutation = useMutation({
    mutationFn: async () => {
      const medPayload = buildMedicinePayloadFromDraft(
        medDraft,
        categoriesQuery.data ?? [],
        false
      );
      const validated = validatePartnerBatchInputs(medPayload.selling_price);
      const createdMed = await partnerApi.createMedicine(medPayload);
      return partnerApi.addInventory({
        medicine_id: createdMed.id,
        ...validated,
      });
    },
    onSuccess: async (item) => {
      await refreshAll();
      setMedDraft(createInitialMedicineDraft(medDraft.categoryId));
      setAddCreateNewMed(false);
      setShowAdd(false);
      setBatchNo('');
      showSuccess(`Created ${item.brand_name} & added batch ${item.batch_number}.`);
    },
    onError: (err) => showError(err, 'Unable to add new tablet and stock batch.'),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      patch,
    }: {
      id: string;
      patch: { total_quantity?: number; partner_price?: string; is_available?: boolean };
    }) => partnerApi.updateInventory(id, patch),
    onSuccess: async () => {
      await refreshAll();
      setEditingItem(null);
      showSuccess('Inventory batch updated.');
    },
    onError: (err) => showError(err, 'Could not update inventory batch.'),
  });

  const meds = useMemo(() => medsQuery.data?.items ?? [], [medsQuery.data?.items]);
  const cats = categoriesQuery.data ?? [];
  const chosenMed = selectedMedId || meds[0]?.id || '';
  const activeCatId = medDraft.categoryId || cats[0]?.id || '';
  const partnerApproved =
    !profileQuery.data || profileQuery.data.verification_status === 'APPROVED';

  const medImageById = useMemo(() => {
    const map = new Map<string, { url: string | null; rx: boolean }>();
    for (const m of meds) {
      map.set(m.id, {
        url: getPrimaryMedicineImage(m.images),
        rx: m.rx_required,
      });
    }
    return map;
  }, [meds]);

  const q = searchQuery.trim().toLowerCase();
  const filteredBatches = useMemo(() => {
    const items = invQuery.data ?? [];
    if (!q) return items;
    return items.filter(
      (i) =>
        i.brand_name.toLowerCase().includes(q) ||
        i.generic_name.toLowerCase().includes(q) ||
        i.batch_number.toLowerCase().includes(q)
    );
  }, [invQuery.data, q]);

  const openEditModal = (item: PartnerInventoryItem) => {
    setEditingItem(item);
    setEditQty(String(item.total_quantity));
    setEditPrice(String(item.partner_price));
  };

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={invQuery.isRefetching || movementsQuery.isRefetching}
        onRefresh={() => void refreshAll()}
      >
        <ScreenHeader
          eyebrow="Store Stockroom"
          title="Partner Inventory"
          subtitle="Manage store batches, unit prices & reservation ledger"
          rightSlot={
            tab === 'BATCHES' ? (
              <PrimaryButton
                title={showAdd ? 'Close' : 'Add Batch'}
                variant="primary"
                size="sm"
                leftIcon={<Plus size={14} color={palette.accentPrimaryText} />}
                onPress={() => setShowAdd((v) => !v)}
              />
            ) : undefined
          }
        />

        <View style={{ marginBottom: SPACING.md }}>
          <SegmentedControl
            value={tab}
            onChange={setTab}
            options={[
              { key: 'BATCHES', label: `Batches (${invQuery.data?.length ?? 0})` },
              { key: 'MOVEMENTS', label: `Ledger (${movementsQuery.data?.length ?? 0})` },
            ]}
          />
        </View>

        {tab === 'BATCHES' ? (
          <View
            style={[
              styles.searchWrap,
              { backgroundColor: palette.surfaceGlass, borderColor: palette.borderSubtle },
            ]}
          >
            <Search size={18} color={palette.textMuted} />
            <TextInput
              value={searchQuery}
              onChangeText={setSearchQuery}
              placeholder="Search store stock or batch..."
              placeholderTextColor={palette.textMuted}
              style={[styles.searchInput, { color: palette.textPrimary }]}
            />
          </View>
        ) : null}

        {tab === 'BATCHES' && showAdd ? (
          <GlassCard style={styles.card}>
            <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
              {addCreateNewMed ? 'Add New Tablet & Stock' : 'Add Medicine Batch'}
            </Text>

            {!partnerApproved ? (
              <Text
                style={[styles.meta, { color: palette.statusWarning, marginBottom: SPACING.md }]}
              >
                Admin pharmacy verification is required before adding new tablets or store stock.
              </Text>
            ) : null}

            <View style={{ marginBottom: SPACING.md }}>
              <SegmentedControl
                value={addCreateNewMed ? 'NEW' : 'EXISTING'}
                onChange={(next) => {
                  const wantNew = next === 'NEW';
                  setAddCreateNewMed(wantNew);
                  if (wantNew) {
                    setMedDraft(createInitialMedicineDraft(medDraft.categoryId));
                  }
                }}
                options={[
                  { key: 'EXISTING', label: 'Existing Tablet' },
                  { key: 'NEW', label: '+ New Tablet & Photo' },
                ]}
              />
            </View>

            {addCreateNewMed ? (
              <>
                <MedicineDraftFields
                  draft={medDraft}
                  onChange={setMedDraft}
                  categories={cats}
                  uploadImage={partnerApi.uploadMedicineImage}
                  allowAutoSku
                  onUploadingChange={setUploadingPhoto}
                />
                <Text style={[styles.meta, { color: palette.textSecondary, marginBottom: SPACING.sm }]}>
                  Initial Store Batch Details
                </Text>
              </>
            ) : meds.length === 0 ? (
              <Text
                style={[styles.meta, { color: palette.statusWarning, marginBottom: SPACING.sm }]}
              >
                Switch to &ldquo;+ New Tablet & Photo&rdquo; above to add a new tablet and stock it.
              </Text>
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chipsRow}
              >
                {meds.map((m) => {
                  const active = chosenMed === m.id;
                  return (
                    <Pressable
                      key={m.id}
                      onPress={() => setSelectedMedId(m.id)}
                      style={[
                        styles.medChip,
                        {
                          backgroundColor: active
                            ? palette.accentPrimary
                            : palette.surfaceLow,
                        },
                      ]}
                    >
                      <Text
                        style={{
                          ...TYPOGRAPHY.caption,
                          fontWeight: '600',
                          color: active ? palette.accentPrimaryText : palette.textSecondary,
                        }}
                      >
                        {m.brand_name} ({m.strength})
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            )}
            <FormInput
              label="Batch Number"
              placeholder="SL-DL65-02"
              autoCapitalize="characters"
              value={batchNo}
              onChangeText={setBatchNo}
            />
            <FormInput
              label="Expiry Date (YYYY-MM-DD)"
              value={expiryDate}
              onChangeText={setExpiryDate}
            />
            <View style={styles.twoCol}>
              <View style={{ flex: 1 }}>
                <FormInput
                  label="Quantity"
                  keyboardType="numeric"
                  value={qty}
                  onChangeText={setQty}
                />
              </View>
              <View style={{ flex: 1 }}>
                <FormInput
                  label="Partner Price (₹)"
                  keyboardType="numeric"
                  value={price}
                  onChangeText={setPrice}
                />
              </View>
            </View>
            <PrimaryButton
              title={addCreateNewMed ? 'Create Tablet & Save Batch' : 'Save Partner Batch'}
              loading={
                addCreateNewMed
                  ? addWithNewMedMutation.isPending
                  : addMutation.isPending
              }
              disabled={
                !partnerApproved ||
                uploadingPhoto ||
                !batchNo.trim() ||
                (addCreateNewMed
                  ? !activeCatId || !medDraft.brand.trim()
                  : !chosenMed)
              }
              onPress={() => {
                if (addCreateNewMed) {
                  addWithNewMedMutation.mutate();
                } else {
                  addMutation.mutate();
                }
              }}
            />
          </GlassCard>
        ) : null}

        {tab === 'MOVEMENTS' ? (
          movementsQuery.isLoading ? (
            <GlassCard>
              <SkeletonBox height={18} width="65%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={14} width="80%" />
            </GlassCard>
          ) : (movementsQuery.data?.length ?? 0) === 0 ? (
            <EmptyStateView
              icon={<Package size={24} color={palette.accentPrimary} />}
              title="No store movements recorded yet"
              description="Batch stock-ins, reservation locks, and handovers will log here."
            />
          ) : (
            <GlassCard padding={0} style={styles.card}>
              {movementsQuery.data?.map((mov, idx, arr) => {
                const isReserveMov =
                  mov.quantity_delta === 0 && mov.reserved_delta !== 0;
                const deltaVal = isReserveMov
                  ? mov.reserved_delta
                  : mov.quantity_delta;
                const deltaLabel = isReserveMov
                  ? `${deltaVal >= 0 ? `+${deltaVal}` : deltaVal} res (Res ${mov.balance_reserved_after})`
                  : `${deltaVal >= 0 ? `+${deltaVal}` : deltaVal} (Bal ${mov.balance_total_after})`;
                return (
                  <View
                    key={mov.id}
                    style={[
                      styles.movRow,
                      idx < arr.length - 1
                        ? {
                            borderBottomWidth: StyleSheet.hairlineWidth,
                            borderBottomColor: palette.divider,
                          }
                        : null,
                    ]}
                  >
                    <View style={{ flex: 1, minWidth: 0 }}>
                      <Text style={[styles.qtyMetric, { color: palette.textPrimary }]}>
                        {mov.notes ?? mov.movement_type.replace(/_/g, ' ')}
                      </Text>
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {formatDateTime(mov.created_at)}
                      </Text>
                    </View>
                    <Text
                      style={[
                        styles.qtyMetric,
                        {
                          color: isReserveMov
                            ? palette.statusWarning
                            : deltaVal >= 0
                              ? palette.statusSuccess
                              : palette.statusDanger,
                        },
                      ]}
                    >
                      {deltaLabel}
                    </Text>
                  </View>
                );
              })}
            </GlassCard>
          )
        ) : invQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={20} width="60%" style={{ marginBottom: 8 }} />
            <SkeletonBox height={14} width="80%" />
          </GlassCard>
        ) : invQuery.isError ? (
          <ErrorStateView
            message="Failed to load partner inventory."
            onRetry={() => void invQuery.refetch()}
          />
        ) : filteredBatches.length === 0 ? (
          <EmptyStateView
            icon={<Package size={24} color={palette.accentPrimary} />}
            title="No partner stock batches match"
            description="Add medicine batches and pricing to receive sourcing requests."
          />
        ) : (
          filteredBatches.map((item) => {
            const medMeta = medImageById.get(item.medicine_id);
            return (
              <GlassCard key={item.id} style={styles.card}>
                <View style={styles.stockTop}>
                  <MedicineThumb
                    imageUrl={medMeta?.url}
                    size={52}
                    rxRequired={medMeta?.rx}
                  />
                  <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                    <View style={styles.rowBetween}>
                      <Text
                        numberOfLines={1}
                        style={[styles.medTitle, { color: palette.textPrimary }]}
                      >
                        {item.brand_name}
                      </Text>
                      <StatusPill
                        label={
                          !item.is_available
                            ? 'Paused'
                            : item.available_quantity === 0
                              ? 'Reserved'
                              : 'Available'
                        }
                        tone={
                          !item.is_available
                            ? 'danger'
                            : item.available_quantity > 0
                              ? 'success'
                              : 'warning'
                        }
                      />
                    </View>
                    <Text style={[styles.subText, { color: palette.textSecondary }]}>
                      {item.generic_name} · {item.strength}
                    </Text>
                    <Text style={[styles.meta, { color: palette.textMuted }]}>
                      Batch {item.batch_number} · Exp {item.expiry_date} ·{' '}
                      <Text style={{ color: palette.accentPrimary, fontWeight: '700' }}>
                        {formatINR(item.partner_price)}
                      </Text>
                    </Text>
                  </View>
                </View>

                <View style={styles.qtyRow}>
                  <Text style={[styles.qtyMetric, { color: palette.textPrimary }]}>
                    Total: {item.total_quantity}
                  </Text>
                  <Text style={[styles.qtyMetric, { color: palette.statusWarning }]}>
                    Reserved: {item.reserved_quantity}
                  </Text>
                  <Text style={[styles.qtyMetric, { color: palette.statusSuccess }]}>
                    Avail: {item.available_quantity}
                  </Text>
                </View>

                <View
                  style={[
                    styles.cardFooter,
                    { borderTopColor: palette.divider },
                  ]}
                >
                  <PrimaryButton
                    title="Edit Qty & Price"
                    variant="secondary"
                    size="sm"
                    leftIcon={<Edit3 size={14} color={palette.accentPrimary} />}
                    onPress={() => openEditModal(item)}
                  />
                  <PrimaryButton
                    title={item.is_available ? 'Pause SKU' : 'Enable SKU'}
                    variant={item.is_available ? 'destructive' : 'primary'}
                    size="sm"
                    loading={updateMutation.isPending}
                    onPress={() =>
                      updateMutation.mutate({
                        id: item.id,
                        patch: { is_available: !item.is_available },
                      })
                    }
                  />
                </View>
              </GlassCard>
            );
          })
        )}
      </KeyboardScrollView>

      <Modal
        visible={Boolean(editingItem)}
        transparent
        animationType="fade"
        onRequestClose={() => setEditingItem(null)}
      >
        <Pressable
          style={styles.backdrop}
          onPress={() => (!updateMutation.isPending ? setEditingItem(null) : undefined)}
        >
          <Pressable style={styles.sheet} onPress={() => {}}>
            <GlassCard>
              <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                Update {editingItem?.brand_name} ({editingItem?.batch_number})
              </Text>
              <Text style={[styles.meta, { color: palette.textSecondary, marginBottom: SPACING.md }]}>
                Reserved: {editingItem?.reserved_quantity ?? 0} unit(s). Total must be ≥ reserved.
              </Text>
              <FormInput
                label="Total Batch Quantity"
                keyboardType="numeric"
                value={editQty}
                onChangeText={setEditQty}
              />
              <FormInput
                label="Partner Unit Price (₹)"
                keyboardType="numeric"
                value={editPrice}
                onChangeText={setEditPrice}
              />
              <View style={styles.btnRow}>
                <PrimaryButton
                  title="Cancel"
                  variant="secondary"
                  disabled={updateMutation.isPending}
                  onPress={() => setEditingItem(null)}
                  style={{ flex: 1 }}
                />
                <PrimaryButton
                  title="Save"
                  loading={updateMutation.isPending}
                  onPress={() => {
                    if (!editingItem) return;
                    const parsedQty = Number.parseInt(editQty, 10);
                    if (
                      Number.isNaN(parsedQty) ||
                      parsedQty < editingItem.reserved_quantity ||
                      parsedQty > 100000
                    ) {
                      showError(
                        new Error(
                          `Quantity must be between ${editingItem.reserved_quantity} and 100000.`
                        )
                      );
                      return;
                    }
                    const priceRaw = editPrice.trim();
                    if (!/^\d+(?:\.\d+)?$/.test(priceRaw) || Number(priceRaw) < 0) {
                      showError(new Error('Enter a valid non-negative partner unit price.'));
                      return;
                    }
                    updateMutation.mutate({
                      id: editingItem.id,
                      patch: {
                        total_quantity: parsedQty,
                        partner_price: priceRaw,
                      },
                    });
                  }}
                  style={{ flex: 1 }}
                />
              </View>
            </GlassCard>
          </Pressable>
        </Pressable>
      </Modal>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    borderRadius: RADII.md,
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: SPACING.md,
    minHeight: 44,
    marginBottom: SPACING.md,
  },
  searchInput: {
    ...TYPOGRAPHY.body,
    flex: 1,
    paddingVertical: SPACING.sm,
  },
  card: {
    marginBottom: SPACING.md,
  },
  cardTitle: {
    ...TYPOGRAPHY.h2,
    marginBottom: SPACING.sm,
  },
  chipsRow: {
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  medChip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: RADII.pill,
  },
  twoCol: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  stockTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: SPACING.md,
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  medTitle: {
    ...TYPOGRAPHY.title,
    flex: 1,
  },
  subText: {
    ...TYPOGRAPHY.caption,
  },
  meta: {
    ...TYPOGRAPHY.caption,
    marginTop: 2,
  },
  movRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
  },
  qtyRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: SPACING.md,
    marginBottom: SPACING.md,
  },
  qtyMetric: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  btnRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.md,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(16, 20, 18, 0.56)',
    justifyContent: 'center',
    padding: SPACING.xl,
  },
  sheet: {
    width: '100%',
  },
});
