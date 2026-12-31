import React, { useMemo, useState } from 'react';
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Search,
  ShieldCheck,
  X,
  XCircle,
  ZoomIn,
  ZoomOut,
} from 'lucide-react-native';
import { medicinesApi } from '../../../api/medicinesApi';
import { prescriptionsApi } from '../../../api/prescriptionsApi';
import { AuthPreviewImage } from '../../../components/ui/AuthPreviewImage';
import { FormInput } from '../../../components/ui/FormInput';
import { GlassCard } from '../../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../../components/ui/KeyboardScrollView';
import { IconButton, PrimaryButton } from '../../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../../components/ui/SkeletonBox';
import { ErrorStateView } from '../../../components/ui/StateViews';
import { StatusPill } from '../../../components/ui/StatusPill';
import { useToast } from '../../../components/ui/ToastProvider';
import { useTheme } from '../../../theme/ThemeContext';
import { PharmacistItemCorrection } from '../../../types/prescriptions';
import { RADII, SPACING, TYPOGRAPHY } from '../../../theme/tokens';
import { formatDateTime, getStatusTone, humanizeStatus } from '../../../utils/format';

export default function AdminPrescriptionReviewScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const { width, height } = useWindowDimensions();
  const queryClient = useQueryClient();

  const [remarks, setRemarks] = useState('');
  const [medSearch, setMedSearch] = useState('');
  const [qtyDrafts, setQtyDrafts] = useState<Record<string, string>>({});
  const [corrections, setCorrections] = useState<
    Record<string, PharmacistItemCorrection>
  >({});

  const [viewerOpen, setViewerOpen] = useState(false);
  const [viewerPage, setViewerPage] = useState(1);
  const [viewerTotalPages, setViewerTotalPages] = useState(1);
  const [zoomed, setZoomed] = useState(false);

  const rxQuery = useQuery({
    queryKey: ['admin', 'prescription', id],
    queryFn: () => prescriptionsApi.getDetail(id),
    enabled: Boolean(id),
  });

  const catalogueQuery = useQuery({
    queryKey: ['medicines', 'pharmacist-lookup', medSearch.trim()],
    queryFn: () =>
      medicinesApi.searchMedicines({
        q: medSearch.trim() || undefined,
        page: 1,
        limit: 40,
      }),
  });

  const setItemPatch = (
    itemId: string,
    patch: Partial<PharmacistItemCorrection>
  ) => {
    setCorrections((prev) => ({
      ...prev,
      [itemId]: {
        is_confirmed_by_pharmacist: true,
        ...prev[itemId],
        ...patch,
        item_id: itemId,
      },
    }));
  };

  const reviewMutation = useMutation({
    mutationFn: (
      decision: 'APPROVED' | 'REJECTED' | 'CLARIFICATION_REQUIRED'
    ) => {
      const mergedCorrections = Object.entries({ ...corrections }).reduce<
        Record<string, PharmacistItemCorrection>
      >((acc, [k, v]) => {
        acc[k] = { ...v };
        return acc;
      }, {});
      for (const [itemId, qStr] of Object.entries(qtyDrafts)) {
        const clean = qStr.trim();
        const parsed = clean ? Number.parseInt(clean, 10) : Number.NaN;
        mergedCorrections[itemId] = {
          is_confirmed_by_pharmacist: true,
          ...mergedCorrections[itemId],
          item_id: itemId,
          pharmacist_corrected_quantity:
            !Number.isNaN(parsed) && parsed >= 1 ? parsed : undefined,
        };
      }
      return prescriptionsApi.reviewPrescription(id, {
        decision,
        remarks: remarks.trim(),
        item_corrections: Object.values(mergedCorrections),
      });
    },
    onSuccess: async (_res, decision) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin', 'prescriptions'] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'prescription', id] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'orders'] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'order'] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'audit-logs'] }),
        queryClient.invalidateQueries({ queryKey: ['notifications'] }),
      ]);
      showSuccess(`Prescription marked ${humanizeStatus(decision)}.`);
      router.back();
    },
    onError: (err) => showError(err, 'Unable to submit review decision.'),
  });

  const rx = rxQuery.data;
  const catalogueItems = useMemo(
    () => catalogueQuery.data?.items ?? [],
    [catalogueQuery.data]
  );

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={rxQuery.isRefetching}
        onRefresh={() => void rxQuery.refetch()}
      >
        <ScreenHeader
          showBack
          backLabel="Rx Queue"
          title="Clinical Rx Review"
          subtitle="Pharmacist verification required before Schedule H/H1 dispensing"
        />

        {rxQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={220} style={{ marginBottom: 12 }} />
            <SkeletonBox height={18} width="65%" />
          </GlassCard>
        ) : rxQuery.isError || !rx ? (
          <ErrorStateView
            message="Could not load prescription details."
            onRetry={() => void rxQuery.refetch()}
          />
        ) : (
          <>
            <GlassCard style={styles.card}>
              <View style={styles.rowBetween}>
                <Text
                  style={[styles.filename, { color: palette.textPrimary }]}
                  numberOfLines={1}
                >
                  {rx.original_filename}
                </Text>
                <StatusPill
                  label={humanizeStatus(rx.status)}
                  tone={getStatusTone(rx.status)}
                />
              </View>

              <Pressable
                accessibilityLabel="Open full prescription viewer"
                onPress={() => {
                  setViewerPage(1);
                  setZoomed(false);
                  setViewerOpen(true);
                }}
                style={styles.previewWrap}
              >
                <AuthPreviewImage
                  prescriptionId={rx.id}
                  page={1}
                  onTotalPages={setViewerTotalPages}
                  style={[styles.rxImage, { borderColor: palette.borderSubtle }]}
                  resizeMode="contain"
                />
                <View
                  style={[
                    styles.zoomHint,
                    { backgroundColor: palette.surfaceGlassStrong },
                  ]}
                >
                  <ZoomIn size={13} color={palette.accentPrimary} />
                  <Text style={[styles.zoomHintText, { color: palette.textPrimary }]}>
                    {viewerTotalPages > 1
                      ? `Zoom / View All ${viewerTotalPages} Pages`
                      : 'Tap to Zoom Scan'}
                  </Text>
                </View>
              </Pressable>

              {rx.latest_extraction ? (
                <View style={styles.metaBlock}>
                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                    Engine: {rx.latest_extraction.engine} · AI signal:{' '}
                    {rx.latest_extraction.overall_confidence
                      ? `${Math.round(Number(rx.latest_extraction.overall_confidence) * 100)}% (not clinical approval)`
                      : 'N/A'}
                  </Text>
                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                    Doctor: {rx.latest_extraction.doctor_name || 'Not extracted'}
                    {rx.latest_extraction.doctor_registration_no
                      ? ` (${rx.latest_extraction.doctor_registration_no})`
                      : ''}
                  </Text>
                  <Text style={[styles.meta, { color: palette.textSecondary }]}>
                    Patient: {rx.latest_extraction.patient_name || 'Not extracted'}
                    {rx.latest_extraction.prescribed_date
                      ? ` · Date: ${rx.latest_extraction.prescribed_date}`
                      : ''}
                  </Text>
                  {rx.customer_notes ? (
                    <Text style={[styles.meta, { color: palette.accentText }]}>
                      Patient Note: {rx.customer_notes}
                    </Text>
                  ) : null}
                </View>
              ) : null}

              {rx.latest_extraction?.warnings.map((w, idx) => (
                <View
                  key={idx}
                  style={[styles.warnBox, { backgroundColor: palette.statusWarningSoft }]}
                >
                  <AlertTriangle size={15} color={palette.statusWarning} />
                  <Text style={[styles.warnText, { color: palette.statusWarning }]}>
                    {w}
                  </Text>
                </View>
              ))}
            </GlassCard>

            <View style={styles.sectionHeaderRow}>
              <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                Extracted Items ({rx.items.length}) · Unmatched: {rx.unmatched_count}
              </Text>
            </View>

            {rx.status === 'NEEDS_REVIEW' && rx.items.length > 0 ? (
              <GlassCard padding={SPACING.sm} style={styles.searchBox}>
                <View style={styles.searchRow}>
                  <Search size={16} color={palette.textMuted} />
                  <TextInput
                    placeholder="Filter catalogue medicines for matching..."
                    placeholderTextColor={palette.textMuted}
                    value={medSearch}
                    onChangeText={setMedSearch}
                    style={[styles.searchInput, { color: palette.textPrimary }]}
                  />
                </View>
              </GlassCard>
            ) : null}

            {rx.items.length === 0 ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.meta, { color: palette.statusWarning }]}>
                  No medicine lines extracted. Request clarification if the scan is illegible.
                </Text>
              </GlassCard>
            ) : (
              rx.items.map((item) => {
                const patch = corrections[item.id];
                const hasMedOverride = Boolean(
                  patch && Object.prototype.hasOwnProperty.call(patch, 'pharmacist_medicine_id')
                );
                const chosenMedId = hasMedOverride
                  ? patch?.pharmacist_medicine_id
                  : (item.pharmacist_medicine_id ?? item.matched_medicine_id);
                const qtyValue =
                  qtyDrafts[item.id] ??
                  item.pharmacist_corrected_quantity?.toString() ??
                  item.quantity?.toString() ??
                  '';

                return (
                  <GlassCard key={item.id} style={styles.card}>
                    <View style={styles.rowBetween}>
                      <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                        {item.pharmacist_corrected_name ||
                          item.extracted_medicine_name ||
                          'Unidentified Medicine'}
                      </Text>
                      <StatusPill
                        label={chosenMedId ? 'MATCHED' : 'UNMATCHED'}
                        tone={chosenMedId ? 'success' : 'warning'}
                      />
                    </View>
                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                      Strength:{' '}
                      {item.pharmacist_corrected_strength ||
                        item.extracted_strength ||
                        '—'}{' '}
                      · Form: {item.extracted_dosage_form || '—'} · Qty:{' '}
                      {item.pharmacist_corrected_quantity ?? item.quantity ?? '—'}
                    </Text>
                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                      Dosage: {item.dosage || '—'} · Freq: {item.frequency || '—'} · Duration:{' '}
                      {item.duration || '—'}
                    </Text>
                    {item.confidence != null || item.match_score != null ? (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        AI Conf:{' '}
                        {item.confidence != null
                          ? `${Math.round(Number(item.confidence) * 100)}%`
                          : '—'}
                        {item.match_score != null
                          ? ` · Match ${Math.round(Number(item.match_score) * 100)}%`
                          : ''}
                      </Text>
                    ) : null}
                    {item.raw_line ? (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        Raw: &ldquo;{item.raw_line}&rdquo;
                      </Text>
                    ) : null}
                    {item.matched_medicine ? (
                      <Text style={[styles.matchName, { color: palette.accentText }]}>
                        Catalogue Match: {item.matched_medicine.brand_name} (
                        {item.matched_medicine.generic_name} · {item.matched_medicine.strength})
                      </Text>
                    ) : null}

                    {rx.status === 'NEEDS_REVIEW' ? (
                      <View style={styles.correctionBlock}>
                        <FormInput
                          label="Pharmacist Corrected Name (Optional)"
                          placeholder="Leave blank to keep extracted"
                          value={
                            patch?.pharmacist_corrected_name ??
                            item.pharmacist_corrected_name ??
                            ''
                          }
                          onChangeText={(val) =>
                            setItemPatch(item.id, { pharmacist_corrected_name: val })
                          }
                        />
                        <FormInput
                          label="Corrected Strength (Optional)"
                          placeholder="e.g. 500 mg"
                          value={
                            patch?.pharmacist_corrected_strength ??
                            item.pharmacist_corrected_strength ??
                            ''
                          }
                          onChangeText={(val) =>
                            setItemPatch(item.id, { pharmacist_corrected_strength: val })
                          }
                        />
                        <FormInput
                          label="Confirmed Dispense Quantity"
                          keyboardType="numeric"
                          placeholder="e.g. 10"
                          value={qtyValue}
                          onChangeText={(val) =>
                            setQtyDrafts((prev) => ({
                              ...prev,
                              [item.id]: val.replace(/[^0-9]/g, ''),
                            }))
                          }
                        />
                        <ScrollView
                          horizontal
                          showsHorizontalScrollIndicator={false}
                          contentContainerStyle={styles.medChips}
                        >
                          {catalogueItems.map((med) => {
                            const selected = chosenMedId === med.id;
                            return (
                              <Pressable
                                key={med.id}
                                onPress={() =>
                                  setItemPatch(item.id, {
                                    pharmacist_medicine_id: selected ? undefined : med.id,
                                  })
                                }
                                style={[
                                  styles.medChip,
                                  {
                                    backgroundColor: selected
                                      ? palette.accentSoft
                                      : palette.surfaceSubtle,
                                    borderColor: selected
                                      ? palette.borderStrong
                                      : palette.borderSubtle,
                                  },
                                ]}
                              >
                                <Text
                                  style={{
                                    ...TYPOGRAPHY.micro,
                                    color: selected
                                      ? palette.accentText
                                      : palette.textSecondary,
                                  }}
                                >
                                  {med.brand_name} ({med.strength})
                                </Text>
                              </Pressable>
                            );
                          })}
                        </ScrollView>
                      </View>
                    ) : null}
                  </GlassCard>
                );
              })
            )}

            {rx.reviews.length > 0 ? (
              <GlassCard style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Pharmacist Audit History
                </Text>
                {rx.reviews.map((rev) => (
                  <View key={rev.id} style={styles.reviewEntry}>
                    <View style={styles.rowBetween}>
                      <StatusPill
                        label={humanizeStatus(rev.decision)}
                        tone={getStatusTone(rev.decision)}
                      />
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {formatDateTime(rev.reviewed_at)}
                      </Text>
                    </View>
                    <Text style={[styles.meta, { color: palette.textPrimary, marginTop: 4 }]}>
                      {rev.remarks}
                    </Text>
                    {rev.pharmacist_name ? (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        Reviewer: {rev.pharmacist_name}
                        {rev.pharmacist_registration_number
                          ? ` (${rev.pharmacist_registration_number})`
                          : ''}
                      </Text>
                    ) : null}
                  </View>
                ))}
              </GlassCard>
            ) : null}

            {rx.status === 'NEEDS_REVIEW' ? (
              <GlassCard elevated style={styles.card}>
                <Text style={[styles.sectionTitle, { color: palette.textPrimary }]}>
                  Clinical Decision
                </Text>
                <FormInput
                  label="Pharmacist Remarks (Required, min 3 chars)"
                  placeholder="Document clinical verification notes or clarification instructions..."
                  value={remarks}
                  onChangeText={setRemarks}
                  multiline
                />
                <View style={styles.decisionStack}>
                  <PrimaryButton
                    title="Approve Prescription"
                    size="md"
                    loading={reviewMutation.isPending}
                    disabled={remarks.trim().length < 3}
                    leftIcon={
                      <ShieldCheck size={17} color={palette.accentPrimaryText} />
                    }
                    onPress={() => reviewMutation.mutate('APPROVED')}
                  />
                  <PrimaryButton
                    title="Request Clarification"
                    variant="secondary"
                    size="md"
                    loading={reviewMutation.isPending}
                    disabled={remarks.trim().length < 3}
                    leftIcon={
                      <CheckCircle2 size={17} color={palette.statusWarning} />
                    }
                    onPress={() => reviewMutation.mutate('CLARIFICATION_REQUIRED')}
                  />
                  <PrimaryButton
                    title="Reject Prescription"
                    variant="destructive"
                    size="md"
                    loading={reviewMutation.isPending}
                    disabled={remarks.trim().length < 3}
                    leftIcon={<XCircle size={17} color={palette.statusDanger} />}
                    onPress={() => reviewMutation.mutate('REJECTED')}
                  />
                </View>
              </GlassCard>
            ) : null}
          </>
        )}
      </KeyboardScrollView>

      <Modal
        visible={viewerOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setViewerOpen(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={[styles.modalBar, { backgroundColor: palette.surfaceGlassStrong }]}>
            <Text
              style={[styles.modalTitle, { color: palette.textPrimary }]}
              numberOfLines={1}
            >
              {rx?.original_filename ?? 'Prescription Scan'}
            </Text>
            <View style={styles.modalControls}>
              <IconButton
                accessibilityLabel={zoomed ? 'Zoom out' : 'Zoom in'}
                variant="glass"
                size="md"
                onPress={() => setZoomed((z) => !z)}
                icon={
                  zoomed ? (
                    <ZoomOut size={17} color={palette.accentPrimary} />
                  ) : (
                    <ZoomIn size={17} color={palette.accentPrimary} />
                  )
                }
              />
              <IconButton
                accessibilityLabel="Close preview"
                variant="destructive"
                size="md"
                onPress={() => setViewerOpen(false)}
                icon={<X size={17} color={palette.statusDanger} />}
              />
            </View>
          </View>

          {rx ? (
            <ScrollView
              style={{ flex: 1 }}
              horizontal={zoomed}
              contentContainerStyle={styles.modalScrollInner}
            >
              <ScrollView contentContainerStyle={styles.modalScrollInner}>
                <AuthPreviewImage
                  prescriptionId={rx.id}
                  page={viewerPage}
                  onTotalPages={setViewerTotalPages}
                  resizeMode="contain"
                  style={{
                    width: zoomed ? Math.round((width - 24) * 1.9) : width - 24,
                    height: zoomed ? Math.round((height - 160) * 1.6) : height - 160,
                  }}
                />
              </ScrollView>
            </ScrollView>
          ) : null}

          {viewerTotalPages > 1 ? (
            <View
              style={[styles.pagerBar, { backgroundColor: palette.surfaceGlassStrong }]}
            >
              <Pressable
                disabled={viewerPage <= 1}
                onPress={() => setViewerPage((p) => Math.max(1, p - 1))}
                style={[styles.pageBtn, viewerPage <= 1 ? { opacity: 0.4 } : null]}
              >
                <ChevronLeft size={18} color={palette.textPrimary} />
                <Text style={{ ...TYPOGRAPHY.caption, color: palette.textPrimary }}>
                  Prev
                </Text>
              </Pressable>
              <Text style={{ ...TYPOGRAPHY.bodyMedium, color: palette.textPrimary }}>
                Page {viewerPage} of {viewerTotalPages}
              </Text>
              <Pressable
                disabled={viewerPage >= viewerTotalPages}
                onPress={() =>
                  setViewerPage((p) => Math.min(viewerTotalPages, p + 1))
                }
                style={[
                  styles.pageBtn,
                  viewerPage >= viewerTotalPages ? { opacity: 0.4 } : null,
                ]}
              >
                <Text style={{ ...TYPOGRAPHY.caption, color: palette.textPrimary }}>
                  Next
                </Text>
                <ChevronRight size={18} color={palette.textPrimary} />
              </Pressable>
            </View>
          ) : null}
        </View>
      </Modal>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingHorizontal: SPACING.lg,
    paddingBottom: SPACING.xxxl,
  },
  card: { marginBottom: SPACING.md },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  filename: { ...TYPOGRAPHY.title, flex: 1 },
  sectionHeaderRow: { marginBottom: SPACING.xs },
  sectionTitle: { ...TYPOGRAPHY.h2, marginBottom: SPACING.sm },
  previewWrap: { position: 'relative', marginBottom: SPACING.sm },
  rxImage: {
    width: '100%',
    height: 220,
    borderRadius: 12,
    borderWidth: 1,
  },
  zoomHint: {
    position: 'absolute',
    right: 8,
    bottom: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADII.pill,
  },
  zoomHintText: { ...TYPOGRAPHY.micro },
  metaBlock: { gap: 4, marginTop: 4 },
  meta: { ...TYPOGRAPHY.caption },
  warnBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    padding: SPACING.sm,
    borderRadius: 10,
    marginTop: SPACING.sm,
  },
  warnText: { ...TYPOGRAPHY.caption, flex: 1 },
  searchBox: { marginBottom: SPACING.sm, borderRadius: RADII.pill },
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.xs,
  },
  searchInput: { ...TYPOGRAPHY.body, flex: 1, paddingVertical: 5 },
  itemName: { ...TYPOGRAPHY.title, flex: 1 },
  matchName: { ...TYPOGRAPHY.caption, fontWeight: '700', marginTop: 4 },
  correctionBlock: { marginTop: SPACING.md },
  medChips: { gap: SPACING.sm, paddingVertical: 4 },
  medChip: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
  },
  reviewEntry: {
    paddingVertical: 8,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: 'rgba(148,163,184,0.2)',
  },
  decisionStack: { gap: SPACING.sm },
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(3, 11, 10, 0.94)',
    paddingTop: 42,
    paddingBottom: 24,
  },
  modalBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginHorizontal: SPACING.md,
    marginBottom: SPACING.sm,
    padding: SPACING.md,
    borderRadius: RADII.md,
  },
  modalTitle: { ...TYPOGRAPHY.title, flex: 1, marginRight: SPACING.sm },
  modalControls: { flexDirection: 'row', gap: SPACING.sm },
  modalBtn: {
    width: 36,
    height: 36,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  modalScrollInner: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 12,
  },
  pagerBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginHorizontal: SPACING.lg,
    marginTop: SPACING.sm,
    padding: SPACING.md,
    borderRadius: RADII.pill,
  },
  pageBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
  },
});
