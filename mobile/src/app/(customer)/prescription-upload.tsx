import React, { useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CameraView, useCameraPermissions } from 'expo-camera';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { router, useLocalSearchParams } from 'expo-router';
import {
  Camera,
  FileText,
  Image as ImageIcon,
  Zap,
  ZapOff,
} from 'lucide-react-native';
import {
  prescriptionsApi,
  UploadPrescriptionFile,
} from '../../api/prescriptionsApi';
import { FormInput } from '../../components/ui/FormInput';
import { GlassCard } from '../../components/ui/GlassCard';
import { KeyboardScrollView } from '../../components/ui/KeyboardScrollView';
import { PrimaryButton } from '../../components/ui/PrimaryButton';
import { ScreenBackground } from '../../components/ui/ScreenBackground';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { useToast } from '../../components/ui/ToastProvider';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

export default function PrescriptionUploadScreen() {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const queryClient = useQueryClient();
  const params = useLocalSearchParams<{
    replaceId?: string;
    returnTo?: string;
  }>();

  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef<CameraView | null>(null);
  const [flash, setFlash] = useState<'off' | 'on'>('off');
  const [selectedFile, setSelectedFile] = useState<UploadPrescriptionFile | null>(
    null
  );
  const [notes, setNotes] = useState('');

  const uploadMutation = useMutation({
    mutationFn: async (file: UploadPrescriptionFile) => {
      if (params.replaceId) {
        return prescriptionsApi.replace(
          params.replaceId,
          file,
          notes.trim() || undefined
        );
      }
      return prescriptionsApi.upload(file, notes.trim() || undefined);
    },
    onSuccess: async (rx) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customer', 'prescriptions'] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'orders'] }),
        queryClient.invalidateQueries({ queryKey: ['customer', 'order'] }),
      ]);
      showSuccess('Prescription uploaded & sent for pharmacist review.');
      if (params.returnTo === 'checkout') {
        router.replace({
          pathname: '/(customer)/checkout',
          params: { selectedRxId: rx.id },
        });
      } else {
        router.replace('/(customer)/prescriptions');
      }
    },
    onError: (err) => showError(err, 'Failed to upload prescription.'),
  });

  const handleCapture = async () => {
    if (!cameraRef.current) return;
    try {
      const photo = await cameraRef.current.takePictureAsync({
        quality: 0.85,
      });
      if (photo?.uri) {
        setSelectedFile({
          uri: photo.uri,
          name: `rx_${Date.now()}.jpg`,
          type: 'image/jpeg',
        });
      }
    } catch (err) {
      showError(err, 'Unable to capture photo. Try gallery or PDF upload.');
    }
  };

  const handlePickGallery = async () => {
    try {
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        quality: 0.85,
      });
      if (!result.canceled && result.assets[0]) {
        const asset = result.assets[0];
        setSelectedFile({
          uri: asset.uri,
          name: asset.fileName || `rx_gallery_${Date.now()}.jpg`,
          type: asset.mimeType || 'image/jpeg',
        });
      }
    } catch (err) {
      showError(err, 'Unable to open photo gallery.');
    }
  };

  const handlePickPdf = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'],
        copyToCacheDirectory: true,
      });
      if (!result.canceled && result.assets[0]) {
        const asset = result.assets[0];
        setSelectedFile({
          uri: asset.uri,
          name: asset.name,
          type: asset.mimeType || 'application/pdf',
        });
      }
    } catch (err) {
      showError(err, 'Unable to read selected document.');
    }
  };

  return (
    <ScreenBackground withBottomInset>
      <KeyboardScrollView contentContainerStyle={styles.container}>
        <ScreenHeader
          showBack
          fallbackHref="/(customer)/prescriptions"
          title={params.replaceId ? 'Replace Prescription' : 'Upload Prescription'}
          subtitle="Encrypted private storage · Pharmacist verified before dispensing"
        />

        {selectedFile ? (
          <GlassCard elevated style={styles.card}>
            <Text style={[styles.previewTitle, { color: palette.textPrimary }]}>
              Ready for AI Extraction & Pharmacist Review
            </Text>
            {selectedFile.type === 'application/pdf' ? (
              <View
                style={[styles.pdfPreview, { backgroundColor: palette.surfaceSubtle }]}
              >
                <FileText size={32} color={palette.accentPrimary} />
                <Text style={[styles.pdfName, { color: palette.textPrimary }]}>
                  {selectedFile.name}
                </Text>
              </View>
            ) : (
              <Image
                source={{ uri: selectedFile.uri }}
                style={styles.capturedImg}
                resizeMode="contain"
              />
            )}

            <FormInput
              label="Notes for Pharmacist (Optional)"
              placeholder="e.g. Dispense full prescribed duration only"
              value={notes}
              onChangeText={setNotes}
            />

            {uploadMutation.isPending ? (
              <View style={styles.progressBox}>
                <ActivityIndicator size="small" color={palette.accentPrimary} />
                <Text style={[styles.progressText, { color: palette.accentPrimary }]}>
                  Uploading privately & running Gemini extraction...
                </Text>
              </View>
            ) : null}

            <View style={styles.actionStack}>
              <PrimaryButton
                title="Upload & Extract"
                size="lg"
                loading={uploadMutation.isPending}
                onPress={() => uploadMutation.mutate(selectedFile)}
              />
              <PrimaryButton
                title="Retake / Choose Another"
                variant="secondary"
                size="md"
                disabled={uploadMutation.isPending}
                onPress={() => setSelectedFile(null)}
              />
            </View>
          </GlassCard>
        ) : (
          <>
            <View style={[styles.scannerBox, { borderColor: palette.borderStrong }]}>
              {Platform.OS === 'web' ? (
                <View style={styles.permBox}>
                  <Camera size={32} color={palette.accentPrimary} />
                  <Text style={[styles.permTitle, { color: palette.textPrimary }]}>
                    Upload Image or PDF
                  </Text>
                  <Text style={[styles.permDesc, { color: palette.textSecondary }]}>
                    Use Gallery or PDF picker below to select a clear scan from your computer or phone.
                  </Text>
                </View>
              ) : permission?.granted ? (
                <CameraView
                  ref={cameraRef}
                  style={styles.camera}
                  facing="back"
                  flash={flash}
                >
                  <View style={styles.reticle}>
                    <View
                      style={[
                        styles.scanLine,
                        { backgroundColor: palette.accentPrimary },
                      ]}
                    />
                  </View>
                </CameraView>
              ) : (
                <View style={styles.permBox}>
                  <Camera size={32} color={palette.accentPrimary} />
                  <Text style={[styles.permTitle, { color: palette.textPrimary }]}>
                    Camera Permission Needed
                  </Text>
                  <Text style={[styles.permDesc, { color: palette.textSecondary }]}>
                    Grant camera access to capture your prescription directly, or pick from Gallery / PDF below.
                  </Text>
                  <PrimaryButton
                    title="Enable Camera"
                    size="md"
                    onPress={() => void requestPermission()}
                  />
                </View>
              )}
            </View>

            <View style={styles.controlsRow}>
              <Pressable
                onPress={() => void handlePickGallery()}
                style={[
                  styles.toolBtn,
                  {
                    backgroundColor: palette.surfaceGlass,
                    borderColor: palette.borderSubtle,
                  },
                ]}
              >
                <ImageIcon size={22} color={palette.textPrimary} />
                <Text style={[styles.toolLabel, { color: palette.textSecondary }]}>
                  Gallery
                </Text>
              </Pressable>

              {Platform.OS !== 'web' ? (
                <Pressable
                  disabled={!permission?.granted}
                  onPress={() => void handleCapture()}
                  style={[
                    styles.captureBtn,
                    {
                      borderColor: palette.accentPrimary,
                      opacity: permission?.granted ? 1 : 0.45,
                    },
                  ]}
                >
                  <View
                    style={[
                      styles.captureInner,
                      { backgroundColor: palette.accentPrimary },
                    ]}
                  >
                    <Camera size={24} color={palette.accentPrimaryText} />
                  </View>
                </Pressable>
              ) : null}

              {Platform.OS !== 'web' ? (
                <Pressable
                  onPress={() => setFlash((prev) => (prev === 'off' ? 'on' : 'off'))}
                  style={[
                    styles.toolBtn,
                    {
                      backgroundColor: palette.surfaceGlass,
                      borderColor: palette.borderSubtle,
                    },
                  ]}
                >
                  {flash === 'on' ? (
                    <Zap size={22} color={palette.accentPrimary} />
                  ) : (
                    <ZapOff size={22} color={palette.textPrimary} />
                  )}
                  <Text style={[styles.toolLabel, { color: palette.textSecondary }]}>
                    Flash
                  </Text>
                </Pressable>
              ) : null}
            </View>

            <PrimaryButton
              title="Upload PDF or File"
              variant="secondary"
              leftIcon={<FileText size={18} color={palette.accentPrimary} />}
              onPress={() => void handlePickPdf()}
              style={{ marginTop: SPACING.md }}
            />

            <Text style={[styles.hint, { color: palette.textMuted }]}>
              Stored privately — only you and an authorized MediBridge pharmacist can view your prescription.
            </Text>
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
  scannerBox: {
    height: 340,
    borderRadius: RADII.xl,
    borderWidth: 1.5,
    overflow: 'hidden',
    marginBottom: SPACING.lg,
  },
  camera: { flex: 1, justifyContent: 'center', padding: SPACING.xl },
  reticle: {
    flex: 1,
    borderWidth: 1.5,
    borderColor: 'rgba(22, 199, 132, 0.55)',
    borderRadius: RADII.md,
    justifyContent: 'center',
  },
  scanLine: { height: 2, opacity: 0.75 },
  permBox: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: SPACING.xl,
    gap: SPACING.md,
  },
  permTitle: { ...TYPOGRAPHY.h2 },
  permDesc: { ...TYPOGRAPHY.body, textAlign: 'center' },
  controlsRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  toolBtn: {
    flex: 1,
    maxWidth: 108,
    height: 62,
    borderRadius: RADII.control,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  toolLabel: { ...TYPOGRAPHY.micro },
  captureBtn: {
    width: 76,
    height: 76,
    borderRadius: 38,
    borderWidth: 3,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 4,
  },
  captureInner: {
    width: '100%',
    height: '100%',
    borderRadius: 34,
    alignItems: 'center',
    justifyContent: 'center',
  },
  hint: {
    ...TYPOGRAPHY.caption,
    textAlign: 'center',
    marginTop: SPACING.md,
  },
  card: { marginTop: SPACING.sm },
  previewTitle: { ...TYPOGRAPHY.title, marginBottom: SPACING.md },
  capturedImg: {
    width: '100%',
    height: 240,
    borderRadius: RADII.md,
    marginBottom: SPACING.md,
  },
  pdfPreview: {
    alignItems: 'center',
    padding: SPACING.xl,
    borderRadius: RADII.md,
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  pdfName: { ...TYPOGRAPHY.bodyMedium },
  progressBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  progressText: { ...TYPOGRAPHY.caption },
  actionStack: { gap: SPACING.sm },
});
