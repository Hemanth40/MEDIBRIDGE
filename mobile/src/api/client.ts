import { Platform } from 'react-native';
import { useAuthStore } from '../store/authStore';
import { AuthTokenResponse } from '../types/auth';

const DEFAULT_API_BASE =
  Platform.OS === 'android'
    ? 'http://10.0.2.2:8000/api/v1'
    : 'http://127.0.0.1:8000/api/v1';

export const API_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '') || DEFAULT_API_BASE;

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessTokenSingleFlight(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = (async () => {
    const { refreshToken, setSession, clearSession } = useAuthStore.getState();
    if (!refreshToken) {
      await clearSession();
      return null;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'ngrok-skip-browser-warning': 'true',
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) {
        // Only invalidate local session when refresh credentials are rejected
        if (response.status === 401 || response.status === 403) {
          await clearSession();
        }
        return null;
      }
      const data = (await response.json()) as AuthTokenResponse;
      await setSession(data);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function ensureFreshAccessToken(forceRefresh = false): Promise<string | null> {
  const { hydrated, hydrate } = useAuthStore.getState();
  if (!hydrated) {
    await hydrate();
  }
  const current = useAuthStore.getState().accessToken;
  if (!forceRefresh && current) {
    return current;
  }
  return refreshAccessTokenSingleFlight();
}

export async function appendMultipartFile(
  form: FormData,
  fieldName: string,
  file: { uri: string; name: string; type: string }
): Promise<void> {
  if (Platform.OS === 'web') {
    const resp = await fetch(file.uri);
    const blob = await resp.blob();
    const webFile =
      typeof File !== 'undefined'
        ? new File([blob], file.name, { type: file.type || blob.type })
        : blob;
    form.append(fieldName, webFile);
    return;
  }
  form.append(fieldName, {
    uri: file.uri,
    name: file.name,
    type: file.type,
  } as unknown as Blob);
}

function formatErrorDetails(details: unknown): string | null {
  if (!Array.isArray(details) || details.length === 0) {
    return null;
  }
  const msgs = details
    .map((entry) => {
      if (!entry || typeof entry !== 'object') return null;
      const e = entry as { loc?: unknown[]; msg?: unknown };
      const msg = typeof e.msg === 'string' ? e.msg : null;
      if (!msg) return null;
      const field = Array.isArray(e.loc)
        ? String(e.loc[e.loc.length - 1] ?? '')
        : '';
      return field && field !== 'body' ? `${field}: ${msg}` : msg;
    })
    .filter((v): v is string => Boolean(v));
  return msgs.length > 0 ? msgs.join(' · ') : null;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean; retryOn401?: boolean } = {}
): Promise<T> {
  const { skipAuth = false, retryOn401 = true, headers, ...rest } = options;
  const { accessToken } = useAuthStore.getState();

  const isFormData =
    typeof FormData !== 'undefined' && rest.body instanceof FormData;

  const mergedHeaders: Record<string, string> = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    'ngrok-skip-browser-warning': 'true',
    ...(headers as Record<string, string> | undefined),
  };
  if (!skipAuth && accessToken) {
    mergedHeaders.Authorization = `Bearer ${accessToken}`;
  }

  const controller =
    typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timeoutId =
    controller && !rest.signal
      ? setTimeout(() => controller.abort(), 60_000)
      : null;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      signal: rest.signal ?? controller?.signal,
      headers: mergedHeaders,
    });
  } catch (err) {
    if (err instanceof Error && err.name === 'AbortError') {
      throw new ApiError(
        408,
        'REQUEST_TIMEOUT',
        'Request timed out. Check your connection or wait a moment if the server is waking up.'
      );
    }
    throw err;
  } finally {
    if (timeoutId) clearTimeout(timeoutId);
  }

  if (response.status === 401 && !skipAuth && retryOn401) {
    const freshToken = await refreshAccessTokenSingleFlight();
    if (freshToken) {
      return apiRequest<T>(path, {
        ...options,
        retryOn401: false,
      });
    }
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const rawText = await response.text();
  let parsed: Record<string, unknown> | null = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText) as Record<string, unknown>;
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errObj = (parsed?.error as Record<string, unknown> | undefined) ?? undefined;
    const rawMsg =
      (typeof errObj?.message === 'string' && errObj.message) ||
      (typeof parsed?.detail === 'string' && parsed.detail) ||
      `Request failed with status ${response.status}`;
    const formattedDetails = formatErrorDetails(errObj?.details);
    const message =
      formattedDetails && rawMsg === 'Request validation failed.'
        ? formattedDetails
        : rawMsg;
    const code = (typeof errObj?.code === 'string' && errObj.code) || 'HTTP_ERROR';
    throw new ApiError(response.status, code, message, errObj?.details);
  }

  if (parsed === null && rawText.trim().length > 0) {
    throw new ApiError(
      response.status,
      'INVALID_RESPONSE',
      'Unexpected server response format. Check your backend server URL.'
    );
  }

  return parsed as T;
}
