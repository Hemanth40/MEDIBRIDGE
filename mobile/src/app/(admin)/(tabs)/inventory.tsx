import React, { useMemo, useState } from 'react';
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Edit3,
  FolderPlus,
  Minus,
  Package,
  Plus,
  RotateCcw,
  Search,
  ShieldAlert,
  Trash2,
} from 'lucide-react-native';
import { inventoryApi } from '../../../api/inventoryApi';
import { medicinesApi } from '../../../api/medicinesApi';
import {
  buildMedicinePayloadFromDraft,
  createInitialMedicineDraft,
  MedicineDraftFields,
  MedicineDraftState,
  medicineToDraft,
  slugify,
} from '../../../components/inventory/MedicineDraftFields';
import { ConfirmModal } from '../../../components/ui/ConfirmModal';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { MedicineThumb } from '../../../components/ui/MedicineThumb';
import { IconButton, PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SegmentedControl } from '../../../components/ui/SegmentedControl';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { Medicine } from '../../../types/commerce';
import { ExpiringBatchAlert, HubInventoryItem } from '../../../types/inventory';
import { formatDateTime, formatINR, getPrimaryMedicineImage } from '../../../utils/format';

export default function AdminInventoryTab() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<'STOCK' | 'ALERTS' | 'CATALOGUE'>('STOCK');
  const [searchQuery, setSearchQuery] = useState('');
  const [showStockIn, setShowStockIn] = useState(false);
  const [stockCreateNewMed, setStockCreateNewMed] = useState(false);
  const [showCreateCat, setShowCreateCat] = useState(false);
  const [showMedForm, setShowMedForm] = useState(false);
  const [editingMed, setEditingMed] = useState<Medicine | null>(null);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);

  const [recallTarget, setRecallTarget] = useState<HubInventoryItem | null>(null);
  const [writeoffTarget, setWriteoffTarget] = useState<ExpiringBatchAlert | null>(null);

  // Stock-in state
  const [selectedMedId, setSelectedMedId] = useState('');
  const [batchNo, setBatchNo] = useState('');
  const [expiryDate, setExpiryDate] = useState('2028-06-30');
  const [stockQty, setStockQty] = useState('50');
  const [unitCost, setUnitCost] = useState('12.50');

  // Category state
  const [catName, setCatName] = useState('');
  const [catSlug, setCatSlug] = useState('');
  const [catDesc, setCatDesc] = useState('');

  // Medicine create/edit state
  const [medDraft, setMedDraft] = useState<MedicineDraftState>(() =>
    createInitialMedicineDraft()
  );

  const hubStockQuery = useQuery({
    queryKey: ['admin', 'inventory'],
    queryFn: () => inventoryApi.listHubInventory(),
  });
  const alertsQuery = useQuery({
    queryKey: ['admin', 'inventory', 'alerts'],
    queryFn: () => inventoryApi.getAlerts(30),
  });
  const movementsQuery = useQuery({
    queryKey: ['admin', 'inventory', 'movements'],
    queryFn: () => inventoryApi.listMovements(25),
  });
  const medicinesQuery = useQuery({
    queryKey: ['admin', 'medicines', 'catalogue'],
    queryFn: () => medicinesApi.searchMedicines({ page: 1, limit: 100 }),
  });
  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: medicinesApi.listCategories,
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin', 'inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'medicines'] }),
      queryClient.invalidateQueries({ queryKey: ['medicines'] }),
      queryClient.invalidateQueries({ queryKey: ['categories'] }),
      queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
    ]);
  };

  const resetMedicineDraft = () => {
    setEditingMed(null);
    setMedDraft(createInitialMedicineDraft(medDraft.categoryId));
  };

  const validateStockBatchInputs = () => {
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
    const parsedQty = Number.parseInt(stockQty, 10);
    if (Number.isNaN(parsedQty) || parsedQty < 1 || parsedQty > 100000) {
      throw new Error('Batch quantity must be between 1 and 100000.');
    }
    const costRaw = unitCost.trim() || '0.00';
    if (!/^\d+(?:\.\d+)?$/.test(costRaw) || Number(costRaw) < 0) {
      throw new Error('Enter a valid non-negative unit cost.');
    }
    return {
      batch_number: batchClean,
      expiry_date: expClean,
      quantity: parsedQty,
      unit_cost: costRaw,
    };
  };

  const stockInMutation = useMutation({
    mutationFn: async () => {
      const validated = validateStockBatchInputs();
      return inventoryApi.stockIn({
        medicine_id: activeMedForStock,
        ...validated,
      });
    },
    onSuccess: async () => {
      await invalidateAll();
      setBatchNo('');
      setShowStockIn(false);
      showSuccess('Central Hub stock batch received.');
    },
    onError: (err) => showError(err, 'Unable to receive Hub batch stock.'),
  });

  const stockInWithNewMedMutation = useMutation({
    mutationFn: async () => {
      const validated = validateStockBatchInputs();
      const payload = buildMedicinePayloadFromDraft(
        medDraft,
        categoriesQuery.data ?? [],
        false
      );
      const med = await medicinesApi.createMedicine(payload);
      return inventoryApi.stockIn({
        medicine_id: med.id,
        ...validated,
      });
    },
    onSuccess: async () => {
      await invalidateAll();
      setBatchNo('');
      resetMedicineDraft();
      setStockCreateNewMed(false);
      setShowStockIn(false);
      showSuccess('New tablet created & Hub stock received.');
    },
    onError: (err) => showError(err, 'Unable to create tablet and receive stock.'),
  });

  const adjustMutation = useMutation({
    mutationFn: inventoryApi.adjustStock,
    onSuccess: async () => {
      await invalidateAll();
      setWriteoffTarget(null);
      showSuccess('Hub inventory adjusted.');
    },
    onError: (err) => showError(err, 'Stock adjustment failed.'),
  });

  const recallMutation = useMutation({
    mutationFn: ({
      batchId,
      recall,
      reason,
    }: {
      batchId: string;
      recall: boolean;
      reason: string;
    }) => inventoryApi.setBatchRecall(batchId, recall, reason),
    onSuccess: async () => {
      await invalidateAll();
      setRecallTarget(null);
      showSuccess('Batch recall status updated.');
    },
    onError: (err) => showError(err, 'Could not update batch recall status.'),
  });

  const createCatMutation = useMutation({
    mutationFn: medicinesApi.createCategory,
    onSuccess: async (created) => {
      await invalidateAll();
      setCatName('');
      setCatSlug('');
      setCatDesc('');
      setShowCreateCat(false);
      setMedDraft((prev) => ({ ...prev, categoryId: created.id }));
      showSuccess(`Category "${created.name}" created.`);
    },
    onError: (err) => showError(err, 'Could not create category.'),
  });

  const saveMedMutation = useMutation({
    mutationFn: async () => {
      const payload = buildMedicinePayloadFromDraft(
        medDraft,
        categoriesQuery.data ?? [],
        !editingMed
      );
      if (editingMed) {
        return medicinesApi.updateMedicine(editingMed.id, {
          category_id: payload.category_id,
          brand_name: payload.brand_name,
          generic_name: payload.generic_name,
          strength: payload.strength,
          dosage_form: payload.dosage_form,
          pack_size: payload.pack_size,
          manufacturer: payload.manufacturer,
          mrp: payload.mrp,
          selling_price: payload.selling_price,
          rx_required: payload.rx_required,
          schedule_class: payload.schedule_class,
          images: payload.images,
        });
      }
      return medicinesApi.createMedicine(payload);
    },
    onSuccess: async () => {
      await invalidateAll();
      showSuccess(editingMed ? 'Medicine updated.' : 'Medicine added to catalogue.');
      setShowMedForm(false);
      resetMedicineDraft();
    },
    onError: (err) => showError(err, 'Could not save medicine.'),
  });

  const meds = useMemo(() => medicinesQuery.data?.items ?? [], [medicinesQuery.data?.items]);
  const cats = categoriesQuery.data ?? [];
  const activeMedForStock = selectedMedId || meds[0]?.id || '';
  const activeCategoryForMed = medDraft.categoryId || cats[0]?.id || '';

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

  const filteredStock = useMemo(() => {
    const items = hubStockQuery.data ?? [];
    if (!q) return items;
    return items.filter(
      (i) =>
        i.brand_name.toLowerCase().includes(q) ||
        i.generic_name.toLowerCase().includes(q) ||
        i.batch_number.toLowerCase().includes(q) ||
        i.sku.toLowerCase().includes(q)
    );
  }, [hubStockQuery.data, q]);

  const filteredMeds = useMemo(() => {
    if (!q) return meds;
    return meds.filter(
      (m) =>
        m.brand_name.toLowerCase().includes(q) ||
        m.generic_name.toLowerCase().includes(q) ||
        m.sku.toLowerCase().includes(q)
    );
  }, [meds, q]);

  const openCreateMed = () => {
    setEditingMed(null);
    setMedDraft(createInitialMedicineDraft(medDraft.categoryId));
    setShowMedForm((v) => !v);
  };

  const openEditMed = (med: Medicine) => {
    setEditingMed(med);
    setMedDraft(medicineToDraft(med));
    setShowMedForm(true);
  };

  const totalAlertsCount =
    (alertsQuery.data?.low_stock.length ?? 0) +
    (alertsQuery.data?.expiring_soon.length ?? 0) +
    (alertsQuery.data?.expired_with_stock.length ?? 0);

  return (
    <ScreenBackground withBottomInset={false}>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={hubStockQuery.isRefetching || medicinesQuery.isRefetching}
        onRefresh={() => void invalidateAll()}
      >
        <ScreenHeader
          eyebrow="Central Warehouse"
          title="Hub Inventory"
          subtitle="Manage batches, stock levels & master SKU catalogue"
          rightSlot={
            <PrimaryButton
              title={
                tab === 'CATALOGUE'
                  ? showMedForm
                    ? 'Close'
                    : 'New SKU'
                  : showStockIn
                    ? 'Close'
                    : 'Stock In'
              }
              variant="primary"
              size="sm"
              leftIcon={<Plus size={14} color={palette.accentPrimaryText} />}
              onPress={() => {
                if (tab === 'CATALOGUE') openCreateMed();
                else setShowStockIn((v) => !v);
              }}
            />
          }
        />

        <View style={{ marginBottom: SPACING.md }}>
          <SegmentedControl
            value={tab}
            onChange={setTab}
            options={[
              {
                key: 'STOCK',
                label: 'Stock',
                badge: hubStockQuery.data?.length ?? 0,
              },
              { key: 'ALERTS', label: 'Alerts', badge: totalAlertsCount },
              { key: 'CATALOGUE', label: 'Catalogue', badge: meds.length },
            ]}
          />
        </View>

        {tab !== 'ALERTS' ? (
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
              placeholder="Search medicine, generic name, or batch..."
              placeholderTextColor={palette.textMuted}
              style={[styles.searchInput, { color: palette.textPrimary }]}
            />
          </View>
        ) : null}

        {tab === 'STOCK' && showStockIn ? (
          <GlassCard style={styles.card}>
            <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
              Receive Hub Batch Stock
            </Text>

            <SegmentedControl
              value={stockCreateNewMed ? 'NEW' : 'EXISTING'}
              onChange={(next) => {
                const wantNew = next === 'NEW';
                setStockCreateNewMed(wantNew);
                if (wantNew) resetMedicineDraft();
              }}
              options={[
                { key: 'EXISTING', label: 'Existing Tablet' },
                { key: 'NEW', label: '+ New Tablet & Photo' },
              ]}
            />

            {stockCreateNewMed ? (
              <MedicineDraftFields
                draft={medDraft}
                onChange={setMedDraft}
                categories={cats}
                uploadImage={medicinesApi.uploadMedicineImage}
                allowAutoSku
                onUploadingChange={setUploadingPhoto}
              />
            ) : meds.length === 0 ? (
              <Text
                style={[styles.meta, { color: palette.statusWarning, marginBottom: SPACING.sm }]}
              >
                Switch to &ldquo;+ New Tablet & Photo&rdquo; above to add a medicine and its initial batch together.
              </Text>
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chipsRow}
              >
                {meds.map((m) => {
                  const chosen = activeMedForStock === m.id;
                  return (
                    <Pressable
                      key={m.id}
                      onPress={() => setSelectedMedId(m.id)}
                      style={[
                        styles.medChip,
                        {
                          backgroundColor: chosen
                            ? palette.accentPrimary
                            : palette.surfaceLow,
                        },
                      ]}
                    >
                      <Text
                        style={{
                          ...TYPOGRAPHY.caption,
                          fontWeight: '600',
                          color: chosen ? palette.accentPrimaryText : palette.textSecondary,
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
              placeholder="DL65-2601A"
              autoCapitalize="characters"
              value={batchNo}
              onChangeText={setBatchNo}
            />
            <FormInput
              label="Expiry Date (YYYY-MM-DD)"
              placeholder="2028-06-30"
              value={expiryDate}
              onChangeText={setExpiryDate}
            />
            <View style={styles.twoCol}>
              <View style={{ flex: 1 }}>
                <FormInput
                  label="Quantity"
                  keyboardType="numeric"
                  value={stockQty}
                  onChangeText={setStockQty}
                />
              </View>
              <View style={{ flex: 1 }}>
                <FormInput
                  label="Unit Cost (₹)"
                  keyboardType="numeric"
                  value={unitCost}
                  onChangeText={setUnitCost}
                />
              </View>
            </View>
            <PrimaryButton
              title={stockCreateNewMed ? 'Create Tablet & Receive Stock' : 'Add Batch to Hub'}
              size="lg"
              loading={
                stockCreateNewMed
                  ? stockInWithNewMedMutation.isPending
                  : stockInMutation.isPending
              }
              disabled={
                uploadingPhoto ||
                !batchNo.trim() ||
                (stockCreateNewMed
                  ? !activeCategoryForMed || !medDraft.brand.trim()
                  : !activeMedForStock)
              }
              onPress={() => {
                if (stockCreateNewMed) {
                  stockInWithNewMedMutation.mutate();
                } else {
                  stockInMutation.mutate();
                }
              }}
            />
          </GlassCard>
        ) : null}

        {tab === 'STOCK' ? (
          hubStockQuery.isLoading ? (
            <GlassCard style={styles.card}>
              <SkeletonBox height={20} width="60%" style={{ marginBottom: 8 }} />
              <SkeletonBox height={14} width="85%" />
            </GlassCard>
          ) : hubStockQuery.isError ? (
            <ErrorStateView
              message="Failed to load Hub inventory."
              onRetry={() => void hubStockQuery.refetch()}
            />
          ) : filteredStock.length === 0 ? (
            <EmptyStateView
              icon={<Package size={24} color={palette.accentPrimary} />}
              title="No Hub stock matches"
              description="Tap Stock In to receive a medicine batch or clear your search filter."
            />
          ) : (
            <>
              {filteredStock.map((item) => {
                const medMeta = medImageById.get(item.medicine_id);
                const fillPct =
                  item.total_quantity > 0
                    ? Math.max(
                        6,
                        Math.min(100, Math.round((item.available_quantity / item.total_quantity) * 100))
                      )
                    : 0;
                const isLow = item.available_quantity <= item.reorder_threshold;
                const statusColor =
                  item.is_recalled || item.is_expired
                    ? palette.statusDanger
                    : isLow
                      ? palette.statusWarning
                      : palette.statusSuccess;

                return (
                  <GlassCard key={item.id} style={styles.card}>
                    <View style={styles.stockTop}>
                      <MedicineThumb
                        imageUrl={medMeta?.url}
                        size={54}
                        rxRequired={medMeta?.rx}
                      />
                      <View style={styles.stockInfo}>
                        <View style={styles.rowBetween}>
                          <Text
                            numberOfLines={2}
                            style={[styles.medTitle, { color: palette.textPrimary }]}
                          >
                            {item.brand_name}
                          </Text>
                          <StatusPill
                            label={
                              item.is_recalled
                                ? 'Recalled'
                                : item.is_expired
                                  ? 'Expired'
                                  : isLow
                                    ? 'Low Stock'
                                    : 'In Stock'
                            }
                            tone={
                              item.is_recalled || item.is_expired
                                ? 'danger'
                                : isLow
                                  ? 'warning'
                                  : 'success'
                            }
                          />
                        </View>
                        <Text style={[styles.subText, { color: palette.textSecondary }]}>
                          {item.generic_name} · {item.strength}
                        </Text>
                        <Text style={[styles.batchLine, { color: palette.textMuted }]}>
                          Batch {item.batch_number} · Exp {item.expiry_date} · Cost{' '}
                          {formatINR(item.unit_cost)}
                        </Text>
                      </View>
                    </View>

                    <View style={styles.stockFooter}>
                      <View style={{ flex: 1, minWidth: 0, gap: 6 }}>
                        <Text style={[styles.availText, { color: statusColor }]}>
                          {item.available_quantity} / {item.total_quantity} available
                          {item.reserved_quantity > 0
                            ? ` (${item.reserved_quantity} res)`
                            : ''}
                        </Text>
                        <View
                          style={[styles.meterTrack, { backgroundColor: palette.surfaceLow }]}
                        >
                          <View
                            style={[
                              styles.meterFill,
                              { backgroundColor: statusColor, width: `${fillPct}%` },
                            ]}
                          />
                        </View>
                      </View>

                      <View style={styles.compactControls}>
                        <View
                          style={[
                            styles.stepperPill,
                            {
                              backgroundColor: palette.surfaceLow,
                              borderColor: palette.borderSubtle,
                            },
                          ]}
                        >
                          <Pressable
                            accessibilityLabel="Decrease Hub batch by 1"
                            disabled={item.available_quantity <= 0 || adjustMutation.isPending}
                            onPress={() =>
                              adjustMutation.mutate({
                                hub_inventory_id: item.id,
                                movement_type: 'ADJUST',
                                quantity_delta: -1,
                                notes: 'Pharmacist cycle count adjustment',
                              })
                            }
                            style={[
                              styles.stepBtn,
                              {
                                backgroundColor: palette.surfaceGlass,
                                borderColor: palette.borderSubtle,
                                opacity: item.available_quantity <= 0 ? 0.45 : 1,
                              },
                            ]}
                          >
                            <Minus size={14} color={palette.textPrimary} />
                          </Pressable>
                          <Text style={[styles.stepVal, { color: palette.textPrimary }]}>
                            {item.total_quantity}
                          </Text>
                          <Pressable
                            accessibilityLabel="Increase Hub batch by 1"
                            disabled={adjustMutation.isPending}
                            onPress={() =>
                              adjustMutation.mutate({
                                hub_inventory_id: item.id,
                                movement_type: 'ADJUST',
                                quantity_delta: 1,
                                notes: 'Pharmacist cycle count adjustment',
                              })
                            }
                            style={[
                              styles.stepBtn,
                              {
                                backgroundColor: palette.surfaceGlass,
                                borderColor: palette.borderSubtle,
                              },
                            ]}
                          >
                            <Plus size={14} color={palette.accentPrimary} />
                          </Pressable>
                        </View>

                        <IconButton
                          accessibilityLabel={item.is_recalled ? 'Lift recall' : 'Recall batch'}
                          variant={item.is_recalled ? 'tonal' : 'destructive'}
                          size="sm"
                          onPress={() => setRecallTarget(item)}
                          icon={
                            item.is_recalled ? (
                              <RotateCcw size={14} color={palette.accentPrimary} />
                            ) : (
                              <ShieldAlert size={14} color={palette.statusDanger} />
                            )
                          }
                        />
                      </View>
                    </View>
                  </GlassCard>
                );
              })}

              {(movementsQuery.data?.length ?? 0) > 0 ? (
                <>
                  <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                    Recent Stock Movements
                  </Text>
                  <GlassCard padding={0} style={styles.card}>
                    {movementsQuery.data?.slice(0, 6).map((mov, idx, arr) => {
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
                            <Text style={[styles.movTitle, { color: palette.textPrimary }]}>
                              {mov.notes ?? mov.movement_type.replace(/_/g, ' ')}
                            </Text>
                            <Text style={[styles.meta, { color: palette.textMuted }]}>
                              {formatDateTime(mov.created_at)}
                            </Text>
                          </View>
                          <Text
                            style={[
                              styles.movDelta,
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
                </>
              ) : null}
            </>
          )
        ) : null}

        {tab === 'ALERTS' ? (
          totalAlertsCount === 0 ? (
            <EmptyStateView
              icon={<Package size={24} color={palette.accentPrimary} />}
              title="All stock batches healthy"
              description="No low-stock medicines, near-expiry batches, or expired inventory detected."
            />
          ) : (
            <>
              {(alertsQuery.data?.expired_with_stock.length ?? 0) > 0 ? (
                <>
                  <Text style={[styles.sectionTitle, { color: palette.statusDanger }]}>
                    Expired Batches With Remaining Stock ({alertsQuery.data?.expired_with_stock.length})
                  </Text>
                  {alertsQuery.data?.expired_with_stock.map((ex) => (
                    <GlassCard key={ex.hub_inventory_id} style={styles.card}>
                      <View style={styles.rowBetween}>
                        <Text style={[styles.medTitle, { color: palette.textPrimary }]}>
                          {ex.brand_name} · {ex.batch_number}
                        </Text>
                        <StatusPill label="Expired" tone="danger" />
                      </View>
                      <Text style={[styles.meta, { color: palette.textSecondary }]}>
                        Expired {ex.expiry_date} · Remaining units: {ex.available_quantity}
                      </Text>
                      {ex.available_quantity > 0 ? (
                        <View style={[styles.cardFooter, { borderTopColor: palette.divider }]}>
                          <PrimaryButton
                            title={`Write Off ${ex.available_quantity} Unit(s)`}
                            variant="destructive"
                            size="sm"
                            leftIcon={<Trash2 size={15} color={palette.statusDanger} />}
                            onPress={() => setWriteoffTarget(ex)}
                          />
                        </View>
                      ) : null}
                    </GlassCard>
                  ))}
                </>
              ) : null}

              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Low-Stock Medicines ({alertsQuery.data?.low_stock.length ?? 0})
              </Text>
              {alertsQuery.data?.low_stock.map((a) => (
                <GlassCard key={a.medicine_id} style={styles.card}>
                  <View style={styles.stockTop}>
                    <MedicineThumb
                      imageUrl={medImageById.get(a.medicine_id)?.url}
                      size={46}
                    />
                    <View style={{ flex: 1, minWidth: 0 }}>
                      <View style={styles.rowBetween}>
                        <Text style={[styles.medTitle, { color: palette.textPrimary }]}>
                          {a.brand_name}
                        </Text>
                        <StatusPill
                          label={
                            a.available_quantity === 0
                              ? 'Out of Hub Stock'
                              : `${a.available_quantity} left`
                          }
                          tone={a.available_quantity === 0 ? 'danger' : 'warning'}
                        />
                      </View>
                      <Text style={[styles.meta, { color: palette.textSecondary }]}>
                        {a.strength} · Reorder threshold {a.reorder_threshold}
                      </Text>
                    </View>
                  </View>
                </GlassCard>
              ))}

              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Expiring Within 30 Days ({alertsQuery.data?.expiring_soon.length ?? 0})
              </Text>
              {alertsQuery.data?.expiring_soon.map((e) => (
                <GlassCard key={e.hub_inventory_id} style={styles.card}>
                  <View style={styles.rowBetween}>
                    <View style={styles.inlineRow}>
                      <AlertTriangle size={16} color={palette.statusWarning} />
                      <Text style={[styles.medTitle, { color: palette.textPrimary }]}>
                        {e.brand_name} · {e.batch_number}
                      </Text>
                    </View>
                    <StatusPill label={`${e.days_remaining}d left`} tone="warning" />
                  </View>
                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                    Expiry: {e.expiry_date} · Available: {e.available_quantity}
                  </Text>
                </GlassCard>
              ))}
            </>
          )
        ) : null}

        {tab === 'CATALOGUE' ? (
          <>
            <View style={styles.catHeader}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary, marginTop: 0 }]}>
                Therapeutic Categories ({cats.length})
              </Text>
              <PrimaryButton
                title={showCreateCat ? 'Close' : 'New Category'}
                variant="secondary"
                size="sm"
                leftIcon={<FolderPlus size={14} color={palette.accentText} />}
                onPress={() => setShowCreateCat((v) => !v)}
              />
            </View>

            {showCreateCat ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                  Create Therapeutic Category
                </Text>
                <FormInput
                  label="Category Name"
                  placeholder="Fever & Pain Relief"
                  value={catName}
                  onChangeText={(txt) => {
                    setCatName(txt);
                    setCatSlug(slugify(txt));
                  }}
                />
                <FormInput
                  label="Slug"
                  placeholder="fever-pain-relief"
                  autoCapitalize="none"
                  value={catSlug}
                  onChangeText={setCatSlug}
                />
                <FormInput
                  label="Description (Optional)"
                  placeholder="Antipyretics and analgesics"
                  value={catDesc}
                  onChangeText={setCatDesc}
                />
                <PrimaryButton
                  title="Save Category"
                  loading={createCatMutation.isPending}
                  disabled={!catName.trim() || !catSlug.trim()}
                  onPress={() =>
                    createCatMutation.mutate({
                      name: catName.trim(),
                      slug: catSlug.trim(),
                      description: catDesc.trim() || undefined,
                      sort_order: cats.length + 1,
                    })
                  }
                />
              </GlassCard>
            ) : null}

            {showMedForm ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.cardTitle, { color: palette.textPrimary }]}>
                  {editingMed ? `Edit ${editingMed.brand_name}` : 'New Medicine Entry'}
                </Text>

                <MedicineDraftFields
                  draft={medDraft}
                  onChange={setMedDraft}
                  categories={cats}
                  uploadImage={medicinesApi.uploadMedicineImage}
                  hideSku={Boolean(editingMed)}
                  onUploadingChange={setUploadingPhoto}
                />

                <PrimaryButton
                  title={editingMed ? 'Update Medicine' : 'Create Medicine'}
                  size="lg"
                  loading={saveMedMutation.isPending}
                  disabled={
                    uploadingPhoto ||
                    !activeCategoryForMed ||
                    (!editingMed && !medDraft.sku.trim()) ||
                    !medDraft.brand.trim()
                  }
                  onPress={() => saveMedMutation.mutate()}
                />
              </GlassCard>
            ) : null}

            {filteredMeds.map((med) => (
              <GlassCard key={med.id} padding={SPACING.md} style={styles.card}>
                <View style={styles.medRow}>
                  <MedicineThumb
                    imageUrl={getPrimaryMedicineImage(med.images)}
                    size={54}
                    rxRequired={med.rx_required}
                  />
                  <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                    <View style={styles.rowBetween}>
                      <Text
                        numberOfLines={1}
                        style={[styles.medTitle, { color: palette.textPrimary }]}
                      >
                        {med.brand_name}
                      </Text>
                      <StatusPill
                        label={med.in_stock ? `Hub: ${med.hub_available_quantity}` : 'Partner Only'}
                        tone={med.in_stock ? 'success' : 'warning'}
                      />
                    </View>
                    <Text style={[styles.subText, { color: palette.textSecondary }]}>
                      {med.generic_name} · {med.strength} · {med.dosage_form}
                    </Text>
                    <Text style={[styles.priceLine, { color: palette.accentPrimary }]}>
                      {formatINR(med.selling_price)}{' '}
                      <Text style={{ color: palette.textMuted, fontWeight: '400' }}>
                        (MRP {formatINR(med.mrp)})
                      </Text>
                    </Text>
                  </View>
                  <IconButton
                    accessibilityLabel={`Edit ${med.brand_name}`}
                    variant="glass"
                    size="md"
                    onPress={() => openEditMed(med)}
                    icon={<Edit3 size={15} color={palette.textPrimary} />}
                  />
                </View>
              </GlassCard>
            ))}
          </>
        ) : null}
      </KeyboardScrollView>

      <ConfirmModal
        visible={Boolean(recallTarget)}
        title={recallTarget?.is_recalled ? 'Lift batch recall?' : 'Recall medicine batch?'}
        description={
          recallTarget
            ? `${recallTarget.brand_name} (${recallTarget.batch_number}) will be ${
                recallTarget.is_recalled
                  ? 'returned to allocatable stock.'
                  : 'immediately excluded from allocation.'
              }`
            : ''
        }
        confirmLabel={recallTarget?.is_recalled ? 'Lift Recall' : 'Confirm Recall'}
        variant={recallTarget?.is_recalled ? 'primary' : 'danger'}
        requireTextInput
        inputLabel="Recall / QA Reason"
        inputPlaceholder="e.g. Manufacturer QA lot recall #42"
        minInputLength={3}
        loading={recallMutation.isPending}
        onCancel={() => setRecallTarget(null)}
        onConfirm={(reason) => {
          if (!recallTarget) return;
          recallMutation.mutate({
            batchId: recallTarget.batch_id,
            recall: !recallTarget.is_recalled,
            reason,
          });
        }}
      />

      <ConfirmModal
        visible={Boolean(writeoffTarget)}
        title="Write off expired stock?"
        description={
          writeoffTarget
            ? `Zero out ${writeoffTarget.available_quantity} expired unit(s) of ${writeoffTarget.brand_name} (${writeoffTarget.batch_number}).`
            : ''
        }
        confirmLabel="Write Off Units"
        variant="danger"
        loading={adjustMutation.isPending}
        onCancel={() => setWriteoffTarget(null)}
        onConfirm={() => {
          if (!writeoffTarget) return;
          adjustMutation.mutate({
            hub_inventory_id: writeoffTarget.hub_inventory_id,
            movement_type: 'EXPIRE_WRITEOFF',
            quantity_delta: -writeoffTarget.available_quantity,
            notes: `Pharmacist expiry write-off for batch ${writeoffTarget.batch_number}`,
          });
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.xl,
    paddingBottom: SPACING.xxxl + 16,
  },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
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
    marginBottom: SPACING.md,
  },
  sectionTitle: {
    ...TYPOGRAPHY.title,
    marginTop: SPACING.sm,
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
  stockInfo: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  inlineRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flex: 1,
  },
  medTitle: {
    ...TYPOGRAPHY.title,
    flex: 1,
  },
  subText: {
    ...TYPOGRAPHY.caption,
  },
  batchLine: {
    ...TYPOGRAPHY.micro,
    fontWeight: '500',
    marginTop: 2,
  },
  stockFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.md,
    marginTop: SPACING.md,
  },
  availText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  meterTrack: {
    height: 6,
    borderRadius: 3,
    overflow: 'hidden',
  },
  meterFill: {
    height: 6,
    borderRadius: 3,
  },
  compactControls: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.xs + 2,
  },
  stepperPill: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 3,
    borderRadius: RADII.control,
    borderWidth: 1,
    gap: 4,
  },
  stepBtn: {
    width: 28,
    height: 28,
    borderRadius: 8,
    borderWidth: StyleSheet.hairlineWidth,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepVal: {
    minWidth: 26,
    textAlign: 'center',
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  recallChip: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
  },
  movRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
  },
  movTitle: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
  },
  movDelta: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
  },
  meta: {
    ...TYPOGRAPHY.caption,
    marginTop: 4,
  },
  catHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SPACING.sm,
  },
  smallPillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADII.pill,
  },
  medRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
  },
  priceLine: {
    ...TYPOGRAPHY.bodyMedium,
    fontWeight: '700',
    marginTop: 2,
  },
  editBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
