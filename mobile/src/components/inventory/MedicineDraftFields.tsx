import React, { useState } from 'react';
import {
  Image,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import { Camera, Image as ImageIcon, X } from 'lucide-react-native';
import { CreateMedicinePayload } from '../../api/medicinesApi';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';
import { Category, Medicine } from '../../types/commerce';
import { getPrimaryMedicineImage, resolveMediaSource } from '../../utils/format';
import { FormInput } from '../ui/FormInput';
import { IconButton, PrimaryButton } from '../ui/PrimaryButton';
import { useToast } from '../ui/ToastProvider';

export const DOSAGE_FORMS = [
  'TABLET',
  'CAPSULE',
  'SYRUP',
  'INJECTION',
  'DROPS',
  'OINTMENT',
  'INHALER',
  'POWDER',
  'CREAM',
  'GEL',
] as const;

export const SCHEDULES = ['OTC', 'H', 'H1', 'X'] as const;

export type ScheduleClass = (typeof SCHEDULES)[number];

export interface MedicineDraftState {
  categoryId: string;
  sku: string;
  brand: string;
  generic: string;
  strength: string;
  dosageForm: string;
  packSize: string;
  manufacturer: string;
  mrp: string;
  price: string;
  scheduleClass: ScheduleClass;
  imageUrl: string;
}

export function slugify(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

export function createInitialMedicineDraft(
  defaultCategoryId = ''
): MedicineDraftState {
  return {
    categoryId: defaultCategoryId,
    sku: '',
    brand: '',
    generic: '',
    strength: '',
    dosageForm: 'TABLET',
    packSize: 'Strip of 10 tablets',
    manufacturer: 'MediBridge Lab',
    mrp: '',
    price: '',
    scheduleClass: 'OTC',
    imageUrl: '',
  };
}

export function medicineToDraft(med: Medicine): MedicineDraftState {
  return {
    categoryId: med.category_id,
    sku: med.sku,
    brand: med.brand_name,
    generic: med.generic_name,
    strength: med.strength,
    dosageForm: med.dosage_form,
    packSize: med.pack_size,
    manufacturer: med.manufacturer,
    mrp: med.mrp,
    price: med.selling_price,
    scheduleClass: (SCHEDULES.includes(med.schedule_class as ScheduleClass)
      ? med.schedule_class
      : 'OTC') as ScheduleClass,
    imageUrl: getPrimaryMedicineImage(med.images) ?? '',
  };
}

export function buildMedicinePayloadFromDraft(
  draft: MedicineDraftState,
  categories: Category[],
  requireSku: boolean
): CreateMedicinePayload {
  const catId = draft.categoryId || categories[0]?.id;
  if (!catId) {
    throw new Error('Select or create a category before adding a medicine.');
  }
  const brandClean = draft.brand.trim();
  if (brandClean.length < 2) {
    throw new Error('Enter a valid medicine or brand name (at least 2 characters).');
  }

  const priceRaw = draft.price.trim();
  const mrpRaw = draft.mrp.trim() || priceRaw || '0.00';
  const sellingRaw = priceRaw || mrpRaw;
  const mrpNum = Number(mrpRaw);
  const sellingNum = Number(sellingRaw);
  if (!Number.isFinite(mrpNum) || mrpNum < 0 || !Number.isFinite(sellingNum) || sellingNum < 0) {
    throw new Error('Enter valid MRP and Selling Price values.');
  }
  if (sellingNum > mrpNum) {
    throw new Error('Selling price cannot exceed MRP.');
  }

  const generatedSku = `MB-${(slugify(brandClean) || 'MED')
    .slice(0, 6)
    .toUpperCase()}-${Math.floor(100 + Math.random() * 900)}`;
  const resolvedSku = draft.sku.trim() || (requireSku ? '' : generatedSku);
  if (!resolvedSku) {
    throw new Error('Enter a valid SKU code.');
  }

  const strengthClean = draft.strength.trim() || 'Standard';
  const genericClean = draft.generic.trim() || brandClean;
  const imgs = draft.imageUrl.trim()
    ? [
        {
          image_url: draft.imageUrl.trim(),
          alt_text: brandClean,
          is_primary: true,
          sort_order: 0,
        },
      ]
    : [];

  return {
    category_id: catId,
    sku: resolvedSku,
    brand_name: brandClean,
    generic_name: genericClean,
    strength: strengthClean,
    dosage_form: draft.dosageForm,
    pack_size: draft.packSize.trim() || 'Strip of 10 tablets',
    manufacturer: draft.manufacturer.trim() || 'MediBridge Lab',
    mrp: mrpRaw,
    selling_price: sellingRaw,
    rx_required: draft.scheduleClass !== 'OTC',
    schedule_class: draft.scheduleClass,
    ingredients: [
      {
        ingredient_name: genericClean,
        strength_value: strengthClean,
        is_primary: true,
      },
    ],
    images: imgs,
  };
}

interface MedicineDraftFieldsProps {
  draft: MedicineDraftState;
  onChange: React.Dispatch<React.SetStateAction<MedicineDraftState>>;
  categories: Category[];
  uploadImage: (file: {
    uri: string;
    name: string;
    type: string;
  }) => Promise<{ image_url: string; filename: string }>;
  allowAutoSku?: boolean;
  hideSku?: boolean;
  onUploadingChange?: (uploading: boolean) => void;
}

export function MedicineDraftFields({
  draft,
  onChange,
  categories,
  uploadImage,
  allowAutoSku = false,
  hideSku = false,
  onUploadingChange,
}: MedicineDraftFieldsProps) {
  const { palette } = useTheme();
  const { showError, showSuccess } = useToast();
  const [uploadingPhoto, setUploadingPhoto] = useState(false);

  const activeCategoryId = draft.categoryId || categories[0]?.id || '';
  const photoSource = resolveMediaSource(draft.imageUrl);

  const updateField = <K extends keyof MedicineDraftState>(
    key: K,
    value: MedicineDraftState[K]
  ) => {
    onChange((prev) => ({ ...prev, [key]: value }));
  };

  const handlePickPhoto = async (sourceType: 'gallery' | 'camera') => {
    try {
      if (sourceType === 'camera') {
        if (Platform.OS === 'web') {
          showError(new Error('Camera capture is unavailable on web; choose Gallery instead.'));
          return;
        }
        const camPerm = await ImagePicker.requestCameraPermissionsAsync();
        if (!camPerm.granted) {
          showError(new Error('Camera permission denied. Enable camera access or use Gallery.'));
          return;
        }
      } else {
        const libPerm = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!libPerm.granted) {
          showError(new Error('Photo library permission denied.'));
          return;
        }
      }

      const res =
        sourceType === 'camera'
          ? await ImagePicker.launchCameraAsync({
              mediaTypes: ['images'],
              quality: 0.82,
            })
          : await ImagePicker.launchImageLibraryAsync({
              mediaTypes: ['images'],
              quality: 0.82,
            });
      if (res.canceled || !res.assets[0]) return;

      const asset = res.assets[0];
      setUploadingPhoto(true);
      onUploadingChange?.(true);
      const uploaded = await uploadImage({
        uri: asset.uri,
        name: asset.fileName ?? `medicine-${Date.now()}.jpg`,
        type: asset.mimeType ?? 'image/jpeg',
      });
      updateField('imageUrl', uploaded.image_url);
      showSuccess('Product photo uploaded.');
    } catch (err) {
      showError(err, 'Could not upload medicine photo.');
    } finally {
      setUploadingPhoto(false);
      onUploadingChange?.(false);
    }
  };

  return (
    <>
      {categories.length > 0 ? (
        <>
          <Text style={[styles.fieldLabel, { color: palette.textPrimary }]}>
            Category
          </Text>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.chipsRow}
          >
            {categories.map((c) => {
              const active = activeCategoryId === c.id;
              return (
                <Pressable
                  key={c.id}
                  onPress={() => updateField('categoryId', c.id)}
                  style={[
                    styles.chip,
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
                    {c.name}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </>
      ) : null}

      {!hideSku ? (
        <FormInput
          label={allowAutoSku ? 'SKU (Optional — auto-generated if blank)' : 'SKU'}
          placeholder="MB-PCM-650"
          autoCapitalize="characters"
          value={draft.sku}
          onChangeText={(v) => updateField('sku', v)}
        />
      ) : null}

      <FormInput
        label="Brand Name"
        placeholder="Dolo 650"
        value={draft.brand}
        onChangeText={(v) => updateField('brand', v)}
      />
      <FormInput
        label="Generic / Salt Name"
        placeholder="Paracetamol"
        value={draft.generic}
        onChangeText={(v) => updateField('generic', v)}
      />
      <FormInput
        label="Strength"
        placeholder="650 mg"
        value={draft.strength}
        onChangeText={(v) => updateField('strength', v)}
      />

      <Text style={[styles.fieldLabel, { color: palette.textPrimary }]}>
        Dosage Form
      </Text>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.chipsRow}
      >
        {DOSAGE_FORMS.map((df) => {
          const active = draft.dosageForm === df;
          return (
            <Pressable
              key={df}
              onPress={() => updateField('dosageForm', df)}
              style={[
                styles.chip,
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
                {df}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      <View style={styles.twoCol}>
        <View style={{ flex: 1 }}>
          <FormInput
            label="Pack Size"
            placeholder="Strip of 10 tablets"
            value={draft.packSize}
            onChangeText={(v) => updateField('packSize', v)}
          />
        </View>
        <View style={{ flex: 1 }}>
          <FormInput
            label="Manufacturer"
            placeholder="Micro Labs"
            value={draft.manufacturer}
            onChangeText={(v) => updateField('manufacturer', v)}
          />
        </View>
      </View>

      <View style={styles.twoCol}>
        <View style={{ flex: 1 }}>
          <FormInput
            label="MRP (₹)"
            placeholder="45.00"
            value={draft.mrp}
            onChangeText={(v) => updateField('mrp', v)}
            keyboardType="numeric"
          />
        </View>
        <View style={{ flex: 1 }}>
          <FormInput
            label="Selling Price (₹)"
            placeholder="40.00"
            value={draft.price}
            onChangeText={(v) => updateField('price', v)}
            keyboardType="numeric"
          />
        </View>
      </View>

      <Text style={[styles.fieldLabel, { color: palette.textPrimary }]}>
        Schedule Classification
      </Text>
      <View style={styles.schedRow}>
        {SCHEDULES.map((sc) => {
          const active = draft.scheduleClass === sc;
          return (
            <Pressable
              key={sc}
              onPress={() => updateField('scheduleClass', sc)}
              style={[
                styles.schedBtn,
                {
                  backgroundColor: active
                    ? palette.accentPrimary
                    : palette.surfaceLow,
                },
              ]}
            >
              <Text
                style={{
                  ...TYPOGRAPHY.micro,
                  color: active ? palette.accentPrimaryText : palette.textSecondary,
                }}
              >
                {sc === 'OTC' ? 'OTC' : `Sched ${sc}`}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <Text style={[styles.fieldLabel, { color: palette.textPrimary }]}>
        Product Photo
      </Text>
      <View style={styles.photoPickerRow}>
        <PrimaryButton
          title={uploadingPhoto ? 'Uploading...' : 'Gallery Photo'}
          variant="secondary"
          size="sm"
          loading={uploadingPhoto}
          leftIcon={<ImageIcon size={14} color={palette.accentPrimary} />}
          onPress={() => void handlePickPhoto('gallery')}
          style={{ flex: 1 }}
        />
        <PrimaryButton
          title="Take Photo"
          variant="secondary"
          size="sm"
          disabled={uploadingPhoto}
          leftIcon={<Camera size={14} color={palette.accentPrimary} />}
          onPress={() => void handlePickPhoto('camera')}
          style={{ flex: 1 }}
        />
      </View>

      {photoSource ? (
        <View
          style={[
            styles.photoPreviewBox,
            { backgroundColor: palette.surfaceLow, borderColor: palette.borderSubtle },
          ]}
        >
          <Image
            source={photoSource}
            style={styles.photoPreviewImg}
            resizeMode="cover"
          />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text
              style={[
                TYPOGRAPHY.caption,
                { color: palette.textPrimary, fontWeight: '600' },
              ]}
            >
              Product photo ready
            </Text>
            <Text numberOfLines={1} style={[TYPOGRAPHY.micro, { color: palette.textMuted }]}>
              {draft.imageUrl}
            </Text>
          </View>
          <IconButton
            accessibilityLabel="Clear medicine photo"
            variant="destructive"
            size="sm"
            onPress={() => updateField('imageUrl', '')}
            icon={<X size={14} color={palette.statusDanger} />}
          />
        </View>
      ) : null}

      <FormInput
        label="Or Image URL (Optional)"
        placeholder="https://..."
        autoCapitalize="none"
        value={draft.imageUrl}
        onChangeText={(v) => updateField('imageUrl', v)}
      />
    </>
  );
}

const styles = StyleSheet.create({
  chipsRow: {
    gap: SPACING.sm,
    marginBottom: SPACING.md,
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: RADII.pill,
  },
  twoCol: {
    flexDirection: 'row',
    gap: SPACING.sm,
  },
  fieldLabel: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    marginBottom: 6,
  },
  schedRow: {
    flexDirection: 'row',
    gap: SPACING.xs,
    marginBottom: SPACING.md,
  },
  schedBtn: {
    flex: 1,
    paddingVertical: 9,
    borderRadius: RADII.pill,
    alignItems: 'center',
  },
  photoPickerRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    marginBottom: SPACING.sm,
  },
  photoPreviewBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
    padding: SPACING.sm,
    borderRadius: RADII.control,
    borderWidth: 1,
    marginBottom: SPACING.md,
  },
  photoPreviewImg: {
    width: 48,
    height: 48,
    borderRadius: 10,
  },
});
