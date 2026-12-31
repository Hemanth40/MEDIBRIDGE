import Constants from 'expo-constants';
import * as Location from 'expo-location';
import * as SecureStore from 'expo-secure-store';
import * as TaskManager from 'expo-task-manager';
import { Platform } from 'react-native';
import { ApiError, ensureFreshAccessToken } from '../api/client';
import { deliveryApi } from '../api/deliveryApi';

export const MEDIBRIDGE_BG_LOCATION_TASK = 'medibridge-delivery-bg-location';
const BG_DELIVERY_KEY = 'medibridge.bg_delivery_id';

let activeDeliveryIdForBg: string | null = null;

async function persistBgDeliveryId(deliveryId: string | null): Promise<void> {
  activeDeliveryIdForBg = deliveryId;
  if (Platform.OS === 'web') {
    try {
      if (deliveryId) localStorage.setItem(BG_DELIVERY_KEY, deliveryId);
      else localStorage.removeItem(BG_DELIVERY_KEY);
    } catch {
      // Ignore web storage constraints.
    }
    return;
  }
  try {
    if (deliveryId) await SecureStore.setItemAsync(BG_DELIVERY_KEY, deliveryId);
    else await SecureStore.deleteItemAsync(BG_DELIVERY_KEY);
  } catch {
    // Ignore storage constraints.
  }
}

async function loadBgDeliveryId(): Promise<string | null> {
  if (activeDeliveryIdForBg) return activeDeliveryIdForBg;
  try {
    const val =
      Platform.OS === 'web'
        ? localStorage.getItem(BG_DELIVERY_KEY)
        : await SecureStore.getItemAsync(BG_DELIVERY_KEY);
    activeDeliveryIdForBg = val;
    return val;
  } catch {
    return null;
  }
}

if (!TaskManager.isTaskDefined(MEDIBRIDGE_BG_LOCATION_TASK)) {
  TaskManager.defineTask(MEDIBRIDGE_BG_LOCATION_TASK, async ({ data, error }) => {
    if (error || !data) {
      return;
    }
    const deliveryId = await loadBgDeliveryId();
    if (!deliveryId) {
      return;
    }

    const payload = data as { locations?: Location.LocationObject[] };
    const latest = payload.locations?.[payload.locations.length - 1];
    if (!latest) return;

    try {
      await ensureFreshAccessToken(false);
      await deliveryApi.sendLocationPing(deliveryId, {
        latitude: latest.coords.latitude.toFixed(6),
        longitude: latest.coords.longitude.toFixed(6),
        heading:
          latest.coords.heading != null && latest.coords.heading >= 0
            ? latest.coords.heading
            : null,
        speed_mps:
          latest.coords.speed != null && latest.coords.speed >= 0
            ? latest.coords.speed
            : null,
        accuracy_m:
          latest.coords.accuracy != null && latest.coords.accuracy >= 0
            ? latest.coords.accuracy
            : null,
      });
    } catch (err) {
      // Stop tracking permanently if delivery was completed, cancelled, failed, or unauthorized
      if (err instanceof ApiError && [403, 404, 409].includes(err.status)) {
        await stopDeliveryBackgroundTracking();
      }
    }
  });
}

export async function startDeliveryBackgroundTracking(
  deliveryId: string
): Promise<boolean> {
  await persistBgDeliveryId(deliveryId);

  // Expo Go (storeClient) runs foreground watch cleanly without native background service.
  if (Constants.executionEnvironment === 'storeClient') {
    return false;
  }

  try {
    const bgPerm = await Location.requestBackgroundPermissionsAsync();
    if (bgPerm.status !== 'granted') {
      return false;
    }

    const started = await Location.hasStartedLocationUpdatesAsync(
      MEDIBRIDGE_BG_LOCATION_TASK
    );
    if (!started) {
      await Location.startLocationUpdatesAsync(MEDIBRIDGE_BG_LOCATION_TASK, {
        accuracy: Location.Accuracy.Balanced,
        timeInterval: 10000,
        distanceInterval: 20,
        foregroundService: {
          notificationTitle: 'MediBridge Live Delivery Active',
          notificationBody: 'Sharing route location for active medicine delivery.',
          notificationColor: '#16C784',
        },
      });
    }
    return true;
  } catch {
    return false;
  }
}

export async function stopDeliveryBackgroundTracking(): Promise<void> {
  await persistBgDeliveryId(null);
  if (Constants.executionEnvironment === 'storeClient') {
    return;
  }
  try {
    const started = await Location.hasStartedLocationUpdatesAsync(
      MEDIBRIDGE_BG_LOCATION_TASK
    );
    if (started) {
      await Location.stopLocationUpdatesAsync(MEDIBRIDGE_BG_LOCATION_TASK);
    }
  } catch {
    // Ignore stop failures when unmounted.
  }
}
