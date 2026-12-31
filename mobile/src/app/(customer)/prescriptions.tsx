import React, { useState } from 'react';
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  FileText,
  Plus,
  RefreshCw,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react-native';
import { prescriptionsApi } from '../../api/prescriptionsApi';
import { AuthPreviewImage } from '../../components/ui/AuthPreviewImage';
import { GlassCard } from '../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { IconButton, PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { SkeletonBox } from '../../components/ui/SkeletonBox';
import { EmptyStateView, ErrorStateView } from '../../components/ui/StateViews';
import { StatusPill } from '../../components/ui/StatusPill';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { formatDateTime, getStatusTone, humanizeStatus } from '../../utils/format';

export default function CustomerPrescriptionsScreen() {
  const { palette } = useTheme();
  const { width, height } = useWindowDimensions();

  const [viewerRxId, setViewerRxId] = useState<string | null>(null);
  const [viewerTitle, setViewerTitle] = useState('');
  const [viewerPage, setViewerPage] = useState(1);
  const [viewerTotalPages, setViewerTotalPages] = useState(1);
  const [zoomed, setZoomed] = useState(false);

  const rxQuery = useQuery({
    queryKey: ['customer', 'prescriptions'],
    queryFn: prescriptionsApi.listMine,
  });

  const openViewer = (id: string, filename: string) => {
    setViewerRxId(id);
    setViewerTitle(filename);
    setViewerPage(1);
    setViewerTotalPages(1);
    setZoomed(false);
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView
        contentContainerStyle={styles.container}
        refreshing={rxQuery.isRefetching}
        onRefresh={() => void rxQuery.refetch()}
      >
        <ScreenHeader
          showBack
          fallbackHref="/(customer)/(tabs)/home"
          title="My Prescriptions"
          subtitle="Private scans & PDFs reviewed by MediBridge pharmacists"
          rightSlot={
            <Pressable
              onPress={() => router.push('/(customer)/prescription-upload')}
              style={[
                styles.addChip,
                {
                  backgroundColor: palette.accentSoft,
                  borderColor: palette.borderStrong,
                },
              ]}
            >
              <Plus size={16} color={palette.accentPrimary} />
              <Text style={[styles.addChipText, { color: palette.accentText }]}>
                Upload Rx
              </Text>
            </Pressable>
          }
        />

        {rxQuery.isLoading ? (
          <GlassCard>
            <SkeletonBox height={140} style={{ marginBottom: 10 }} />
            <SkeletonBox height={16} width="70%" />
          </GlassCard>
        ) : rxQuery.isError ? (
          <ErrorStateView
            message="Could not fetch prescriptions."
            onRetry={() => void rxQuery.refetch()}
          />
        ) : (rxQuery.data?.length ?? 0) === 0 ? (
          <EmptyStateView
            icon={<FileText size={24} color={palette.accentPrimary} />}
            title="No prescriptions uploaded yet"
            description="Upload a clear photo or PDF of your doctor prescription so our pharmacist can verify Schedule H/H1 medicines."
            actionLabel="Upload Prescription"
            onAction={() => router.push('/(customer)/prescription-upload')}
          />
        ) : (
          rxQuery.data?.map((rx) => {
            const latestReview = rx.reviews[0];
            const needsReplace =
              (rx.status === 'CLARIFICATION_REQUIRED' ||
                rx.status === 'REJECTED' ||
                rx.status === 'FAILED') &&
              !rx.replaced_by_prescription_id;

            const confidencePct = rx.latest_extraction?.overall_confidence
              ? Math.round(Number(rx.latest_extraction.overall_confidence) * 100)
              : null;

            return (
              <GlassCard key={rx.id} elevated={needsReplace} style={styles.card}>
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
                  accessibilityLabel={`Inspect ${rx.original_filename}`}
                  onPress={() => openViewer(rx.id, rx.original_filename)}
                  style={styles.previewWrap}
                >
                  <AuthPreviewImage
                    prescriptionId={rx.id}
                    page={1}
                    style={[styles.previewImg, { borderColor: palette.borderSubtle }]}
                    resizeMode="cover"
                  />
                  <View
                    style={[
                      styles.zoomHint,
                      { backgroundColor: palette.surfaceGlassStrong },
                    ]}
                  >
                    <ZoomIn size={13} color={palette.accentPrimary} />
                    <Text style={[styles.zoomHintText, { color: palette.textPrimary }]}>
                      Tap to Inspect Full Scan
                    </Text>
                  </View>
                </Pressable>

                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  Uploaded {formatDateTime(rx.created_at)} ·{' '}
                  {rx.latest_extraction?.engine ?? 'Pending'} · {rx.items.length} item(s)
                </Text>

                {rx.replaced_by_prescription_id ? (
                  <View
                    style={[styles.supersededBox, { backgroundColor: palette.surfaceSubtle }]}
                  >
                    <Text style={[styles.meta, { color: palette.textSecondary }]}>
                      Superseded by a newer replacement scan.
                    </Text>
                  </View>
                ) : null}

                {rx.latest_extraction ? (
                  <View style={styles.extractionMeta}>
                    {rx.latest_extraction.doctor_name ? (
                      <Text style={[styles.meta, { color: palette.textSecondary }]}>
                        Dr. {rx.latest_extraction.doctor_name}
                        {rx.latest_extraction.clinic_name
                          ? ` · ${rx.latest_extraction.clinic_name}`
                          : ''}
                      </Text>
                    ) : null}
                    {confidencePct !== null ? (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        AI extraction signal: {confidencePct}% (informational only — clinical verification by pharmacist)
                      </Text>
                    ) : null}
                    {rx.latest_extraction.warnings.map((w, idx) => (
                      <Text
                        key={idx}
                        style={[styles.warningLine, { color: palette.statusWarning }]}
                      >
                        • {w}
                      </Text>
                    ))}
                  </View>
                ) : null}

                {rx.items.map((item) => (
                  <View key={item.id} style={styles.itemLine}>
                    <Text style={[styles.itemName, { color: palette.textPrimary }]}>
                      •{' '}
                      {item.pharmacist_corrected_name ??
                        item.matched_medicine?.brand_name ??
                        item.extracted_medicine_name ??
                        item.raw_line ??
                        'Unrecognized item'}{' '}
                      {(item.pharmacist_corrected_strength ?? item.extracted_strength)
                        ? `(${item.pharmacist_corrected_strength ?? item.extracted_strength})`
                        : ''}
                      {(item.pharmacist_corrected_quantity ?? item.quantity)
                        ? ` × ${item.pharmacist_corrected_quantity ?? item.quantity}`
                        : ''}
                    </Text>
                    {item.matched_medicine ? (
                      <Text style={[styles.matchText, { color: palette.accentText }]}>
                        Matched: {item.matched_medicine.brand_name}{' '}
                        {item.matched_medicine.strength}
                        {item.is_confirmed_by_pharmacist ? ' (Confirmed)' : ''}
                      </Text>
                    ) : (
                      <Text style={[styles.matchText, { color: palette.statusWarning }]}>
                        Unmatched — awaiting pharmacist review
                      </Text>
                    )}
                  </View>
                ))}

                {latestReview ? (
                  <View
                    style={[
                      styles.reviewBox,
                      {
                        backgroundColor: needsReplace
                          ? palette.statusWarningSoft
                          : palette.surfaceSubtle,
                      },
                    ]}
                  >
                    <AlertTriangle
                      size={15}
                      color={
                        needsReplace ? palette.statusWarning : palette.textSecondary
                      }
                    />
                    <View style={{ flex: 1 }}>
                      <Text
                        style={[
                          styles.reviewText,
                          {
                            color: needsReplace
                              ? palette.statusWarning
                              : palette.textSecondary,
                          },
                        ]}
                      >
                        Pharmacist: {latestReview.remarks}
                      </Text>
                      {latestReview.pharmacist_name ? (
                        <Text style={[styles.reviewerSub, { color: palette.textMuted }]}>
                          Reviewed by {latestReview.pharmacist_name}
                          {latestReview.pharmacist_registration_number
                            ? ` (Reg: ${latestReview.pharmacist_registration_number})`
                            : ''}
                        </Text>
                      ) : null}
                    </View>
                  </View>
                ) : null}

                {needsReplace ? (
                  <View
                    style={{
                      flexDirection: 'row',
                      justifyContent: 'flex-end',
                      marginTop: SPACING.md,
                      paddingTop: SPACING.sm,
                      borderTopWidth: StyleSheet.hairlineWidth,
                      borderTopColor: palette.divider,
                    }}
                  >
                    <PrimaryButton
                      title="Upload Replacement"
                      variant="primary"
                      size="sm"
                      leftIcon={
                        <RefreshCw size={14} color={palette.accentPrimaryText} />
                      }
                      onPress={() =>
                        router.push({
                          pathname: '/(customer)/prescription-upload',
                          params: { replaceId: rx.id },
                        })
                      }
                    />
                  </View>
                ) : null}
              </GlassCard>
            );
          })
        )}
      </KeyboardScrollView>

      <Modal
        visible={Boolean(viewerRxId)}
        transparent
        animationType="fade"
        onRequestClose={() => setViewerRxId(null)}
      >
        <View style={styles.modalBackdrop}>
          <View style={[styles.modalBar, { backgroundColor: palette.surfaceGlassStrong }]}>
            <Text
              style={[styles.modalTitle, { color: palette.textPrimary }]}
              numberOfLines={1}
            >
              {viewerTitle}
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
                onPress={() => setViewerRxId(null)}
                icon={<X size={17} color={palette.statusDanger} />}
              />
            </View>
          </View>

          {viewerRxId ? (
            <ScrollView
              style={{ flex: 1 }}
              horizontal={zoomed}
              contentContainerStyle={styles.modalScrollInner}
            >
              <ScrollView contentContainerStyle={styles.modalScrollInner}>
                <AuthPreviewImage
                  prescriptionId={viewerRxId}
                  page={viewerPage}
                  onTotalPages={setViewerTotalPages}
                  resizeMode="contain"
                  style={{
                    width: zoomed ? Math.round((width - 24) * 1.9) : width - 24,
                    height: zoomed
                      ? Math.round((height - 160) * 1.6)
                      : height - 160,
                  }}
                />
              </ScrollView>
            </ScrollView>
          ) : null}

          {viewerTotalPages > 1 ? (
            <View
              style={[
                styles.pagerBar,
                { backgroundColor: palette.surfaceGlassStrong },
              ]}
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
  addChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    borderRadius: RADII.pill,
    borderWidth: 1,
  },
  addChipText: { ...TYPOGRAPHY.caption, fontWeight: '700' },
  card: { marginBottom: SPACING.md },
  rowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  filename: { ...TYPOGRAPHY.title, flex: 1 },
  previewWrap: { position: 'relative', marginBottom: SPACING.sm },
  previewImg: {
    width: '100%',
    height: 165,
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
  meta: { ...TYPOGRAPHY.caption },
  supersededBox: {
    padding: SPACING.sm,
    borderRadius: RADII.sm,
    marginTop: SPACING.xs,
  },
  extractionMeta: { marginTop: SPACING.xs, gap: 3 },
  warningLine: { ...TYPOGRAPHY.micro },
  itemLine: { marginTop: 6 },
  itemName: { ...TYPOGRAPHY.bodyMedium },
  matchText: { ...TYPOGRAPHY.micro, marginLeft: 10 },
  reviewBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    padding: SPACING.md,
    borderRadius: 12,
    marginTop: SPACING.md,
  },
  reviewText: { ...TYPOGRAPHY.caption },
  reviewerSub: { ...TYPOGRAPHY.micro, marginTop: 2 },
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
