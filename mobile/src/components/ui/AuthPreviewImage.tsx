import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  ImageStyle,
  StyleProp,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { API_BASE_URL, ensureFreshAccessToken } from '../../api/client';
import { useTheme } from '../../theme/ThemeContext';
import { TYPOGRAPHY } from '../../theme/tokens';

/**
 * Loads authenticated prescription PNG previews (supports images and multi-page PDFs)
 * through single-flight JWT refresh and renders securely across Expo Go and Web.
 */
export function AuthPreviewImage({
  prescriptionId,
  page = 1,
  style,
  resizeMode = 'contain',
  onTotalPages,
}: {
  prescriptionId: string;
  page?: number;
  style?: StyleProp<ImageStyle>;
  resizeMode?: 'contain' | 'cover';
  onTotalPages?: (pages: number) => void;
}) {
  const { palette } = useTheme();
  const requestKey = `${prescriptionId}:${page}`;
  const [fetchState, setFetchState] = useState<{
    key: string;
    dataUri: string | null;
    failed: boolean;
  }>({ key: '', dataUri: null, failed: false });

  useEffect(() => {
    let cancelled = false;
    const key = `${prescriptionId}:${page}`;

    const fetchWithAuth = async (forceRefresh: boolean): Promise<Response> => {
      const token = await ensureFreshAccessToken(forceRefresh);
      if (!token) {
        throw new Error('Not authenticated');
      }
      return fetch(
        `${API_BASE_URL}/prescriptions/${prescriptionId}/preview?page=${page}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
            'ngrok-skip-browser-warning': 'true',
          },
        }
      );
    };

    (async () => {
      try {
        let resp = await fetchWithAuth(false);
        if (resp.status === 401) {
          resp = await fetchWithAuth(true);
        }
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const totalHdr = resp.headers.get('x-total-pages');
        if (totalHdr && onTotalPages && !cancelled) {
          const n = Number.parseInt(totalHdr, 10);
          if (!Number.isNaN(n) && n >= 1) onTotalPages(n);
        }
        const blob = await resp.blob();
        const reader = new FileReader();
        reader.onloadend = () => {
          if (!cancelled && typeof reader.result === 'string') {
            setFetchState({ key, dataUri: reader.result, failed: false });
          }
        };
        reader.onerror = () => {
          if (!cancelled) {
            setFetchState({ key, dataUri: null, failed: true });
          }
        };
        reader.readAsDataURL(blob);
      } catch {
        if (!cancelled) {
          setFetchState({ key, dataUri: null, failed: true });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [prescriptionId, page, onTotalPages]);

  const loading = fetchState.key !== requestKey;

  if (loading) {
    return (
      <View style={[styles.placeholder, { backgroundColor: palette.surfaceSubtle }, style]}>
        <ActivityIndicator size="small" color={palette.accentPrimary} />
      </View>
    );
  }

  if (fetchState.failed || !fetchState.dataUri) {
    return (
      <View style={[styles.placeholder, { backgroundColor: palette.surfaceSubtle }, style]}>
        <Text style={[styles.errText, { color: palette.textMuted }]}>
          Preview unavailable
        </Text>
      </View>
    );
  }

  return (
    <Image
      source={{ uri: fetchState.dataUri }}
      style={style}
      resizeMode={resizeMode}
    />
  );
}

const styles = StyleSheet.create({
  placeholder: {
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 12,
  },
  errText: {
    ...TYPOGRAPHY.caption,
  },
});
