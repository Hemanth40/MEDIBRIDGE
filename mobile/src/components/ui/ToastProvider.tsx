import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { Animated, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

export type ToastType = 'success' | 'error' | 'info';

interface ToastState {
  id: number;
  type: ToastType;
  message: string;
}

interface ToastContextValue {
  showToast: (type: ToastType, message: string) => void;
  showSuccess: (message: string) => void;
  showError: (err: unknown, fallback?: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const { palette } = useTheme();
  const insets = useSafeAreaInsets();
  const [toast, setToast] = useState<ToastState | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [opacity] = useState(() => new Animated.Value(0));

  const dismiss = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    Animated.timing(opacity, {
      toValue: 0,
      duration: 180,
      useNativeDriver: true,
    }).start(() => setToast(null));
  }, [opacity]);

  const showToast = useCallback(
    (type: ToastType, message: string) => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      setToast({ id: Date.now(), type, message });
      Animated.timing(opacity, {
        toValue: 1,
        duration: 200,
        useNativeDriver: true,
      }).start();
      timerRef.current = setTimeout(dismiss, 3400);
    },
    [dismiss, opacity]
  );

  const showSuccess = useCallback(
    (message: string) => showToast('success', message),
    [showToast]
  );

  const showError = useCallback(
    (err: unknown, fallback = 'Action could not be completed.') => {
      const msg =
        err instanceof Error && err.message ? err.message : fallback;
      showToast('error', msg);
    },
    [showToast]
  );

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const borderCol =
    toast?.type === 'success'
      ? palette.statusSuccess
      : toast?.type === 'error'
        ? palette.statusDanger
        : palette.statusInfo;

  const bgCol =
    toast?.type === 'success'
      ? palette.surfaceGlassStrong
      : toast?.type === 'error'
        ? palette.surfaceGlassStrong
        : palette.surfaceGlassStrong;

  return (
    <ToastContext.Provider value={{ showToast, showSuccess, showError }}>
      <View style={styles.root}>
        {children}
        {toast ? (
          <Animated.View
            pointerEvents="box-none"
            style={[
              styles.toastWrap,
              { top: insets.top + 10, opacity },
            ]}
          >
            <View
              accessibilityRole="alert"
              style={[
                styles.toastCard,
                {
                  backgroundColor: bgCol,
                  borderColor: borderCol,
                },
              ]}
            >
              {toast.type === 'success' ? (
                <CheckCircle2 size={18} color={palette.statusSuccess} />
              ) : toast.type === 'error' ? (
                <AlertCircle size={18} color={palette.statusDanger} />
              ) : (
                <Info size={18} color={palette.statusInfo} />
              )}
              <Text
                style={[styles.toastText, { color: palette.textPrimary }]}
                numberOfLines={3}
              >
                {toast.message}
              </Text>
              <Pressable onPress={dismiss} hitSlop={10}>
                <X size={16} color={palette.textMuted} />
              </Pressable>
            </View>
          </Animated.View>
        ) : null}
      </View>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  return ctx;
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  toastWrap: {
    position: 'absolute',
    left: SPACING.lg,
    right: SPACING.lg,
    zIndex: 999,
  },
  toastCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.md,
    borderRadius: RADII.md,
    borderWidth: 1.5,
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.25,
    shadowRadius: 16,
    elevation: 6,
  },
  toastText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '600',
    flex: 1,
  },
});
