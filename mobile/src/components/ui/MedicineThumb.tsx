import React, { useState } from 'react';
import { Image, StyleSheet, View } from 'react-native';
import { Pill } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII } from '../../theme/tokens';
import { resolveMediaSource } from '../../utils/format';

export function MedicineThumb({
  imageUrl,
  size = 52,
  rxRequired = false,
}: {
  imageUrl?: string | null;
  size?: number;
  rxRequired?: boolean;
}) {
  const { palette } = useTheme();
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const source = resolveMediaSource(imageUrl);
  const errored = Boolean(imageUrl && failedUrl === imageUrl);

  if (source && !errored) {
    return (
      <View
        style={[
          styles.frame,
          {
            width: size,
            height: size,
            backgroundColor: palette.surfaceSubtle,
            borderColor: palette.borderSubtle,
          },
        ]}
      >
        <Image
          source={source}
          style={{ width: size, height: size }}
          resizeMode="cover"
          onError={() => setFailedUrl(imageUrl ?? null)}
        />
      </View>
    );
  }

  return (
    <View
      style={[
        styles.frame,
        {
          width: size,
          height: size,
          backgroundColor: rxRequired ? palette.statusWarningSoft : palette.accentSoft,
          borderColor: palette.borderSubtle,
        },
      ]}
    >
      <Pill
        size={Math.round(size * 0.44)}
        color={rxRequired ? palette.statusWarning : palette.accentPrimary}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    borderRadius: RADII.md,
    borderWidth: 1,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
});
