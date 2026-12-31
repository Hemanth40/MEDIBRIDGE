import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { create } from 'zustand';
import { AuthTokenResponse, RoleCode, UserSummary } from '../types/auth';

const KEYS = {
  ACCESS: 'medibridge.access_token',
  REFRESH: 'medibridge.refresh_token',
  USER: 'medibridge.user_summary',
};

async function secureSet(key: string, value: string): Promise<void> {
  if (Platform.OS === 'web') {
    try {
      localStorage.setItem(key, value);
    } catch {
      // Ignore storage failures on restricted web contexts.
    }
    return;
  }
  await SecureStore.setItemAsync(key, value);
}

async function secureGet(key: string): Promise<string | null> {
  if (Platform.OS === 'web') {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }
  return SecureStore.getItemAsync(key);
}

async function secureDelete(key: string): Promise<void> {
  if (Platform.OS === 'web') {
    try {
      localStorage.removeItem(key);
    } catch {
      // Ignore.
    }
    return;
  }
  await SecureStore.deleteItemAsync(key);
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: UserSummary | null;
  hydrated: boolean;
  setSession: (payload: AuthTokenResponse) => Promise<void>;
  setUser: (user: UserSummary) => Promise<void>;
  clearSession: () => Promise<void>;
  hydrate: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  refreshToken: null,
  user: null,
  hydrated: false,

  setSession: async (payload: AuthTokenResponse) => {
    await Promise.all([
      secureSet(KEYS.ACCESS, payload.access_token),
      secureSet(KEYS.REFRESH, payload.refresh_token),
      secureSet(KEYS.USER, JSON.stringify(payload.user)),
    ]);
    set({
      accessToken: payload.access_token,
      refreshToken: payload.refresh_token,
      user: payload.user,
      hydrated: true,
    });
  },

  setUser: async (user: UserSummary) => {
    await secureSet(KEYS.USER, JSON.stringify(user));
    set({ user });
  },

  clearSession: async () => {
    await Promise.all([
      secureDelete(KEYS.ACCESS),
      secureDelete(KEYS.REFRESH),
      secureDelete(KEYS.USER),
    ]);
    set({
      accessToken: null,
      refreshToken: null,
      user: null,
      hydrated: true,
    });
  },

  hydrate: async () => {
    try {
      const [accessToken, refreshToken, rawUser] = await Promise.all([
        secureGet(KEYS.ACCESS),
        secureGet(KEYS.REFRESH),
        secureGet(KEYS.USER),
      ]);
      const user = rawUser ? (JSON.parse(rawUser) as UserSummary) : null;
      set({
        accessToken,
        refreshToken,
        user,
        hydrated: true,
      });
    } catch {
      set({
        accessToken: null,
        refreshToken: null,
        user: null,
        hydrated: true,
      });
    }
  },
}));

export function getHomeRouteForRole(role: RoleCode): string {
  switch (role) {
    case 'CUSTOMER':
      return '/(customer)/(tabs)/home';
    case 'ADMIN_PHARMACIST':
      return '/(admin)/(tabs)/dashboard';
    case 'PARTNER_PHARMACY':
      return '/(partner)/(tabs)/home';
    case 'DELIVERY_PARTNER':
      return '/(delivery)/(tabs)/home';
  }
}
