import React, { useMemo, useRef, useState } from 'react';
import {
  GestureResponderEvent,
  Image,
  ImageURISource,
  LayoutChangeEvent,
  NativeModules,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { router } from 'expo-router';
import { BlurView } from 'expo-blur';
import Svg, { Defs, LinearGradient, Path, Stop } from 'react-native-svg';
import {
  Bike,
  Clock,
  LocateFixed,
  MapPin,
  Maximize2,
  Minus,
  Navigation,
  Plus,
  Radio,
  Store,
  Warehouse,
} from 'lucide-react-native';
import { API_BASE_URL } from '../../api/client';
import { IconButton } from '../ui/PrimaryButton';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

export interface MediBridgeMapProps {
  pickupLat: number;
  pickupLng: number;
  pickupLabel: string;
  pickupType?: 'HUB' | 'PARTNER' | string;
  dropLat: number;
  dropLng: number;
  dropLabel: string;
  riderLat?: number | null;
  riderLng?: number | null;
  lastLocationAt?: string | null;
  locationStale?: boolean;
  geometryCoordinates?: [number, number][]; // [[lng, lat], ...]
  distanceMeters?: number | null;
  durationSeconds?: number | null;
  routeSource?: string;
  height?: number;
  compact?: boolean;
  interactive?: boolean;
  deliveryId?: string;
  orderId?: string;
  onOpenFullMap?: () => void;
}

const TILE_SIZE = 256;

function formatDistance(meters?: number | null): string {
  if (!meters || meters <= 0) return 'Calculating';
  if (meters < 1000) return `${meters} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return '--';
  const mins = Math.max(1, Math.round(seconds / 60));
  return `${mins} min`;
}

function formatFreshness(iso?: string | null, stale?: boolean): string {
  if (!iso) return 'Awaiting GPS';
  const diffSec = Math.max(
    0,
    Math.round((Date.now() - new Date(iso).getTime()) / 1000)
  );
  const label =
    diffSec < 60
      ? `${diffSec}s ago`
      : diffSec < 3600
        ? `${Math.floor(diffSec / 60)}m ago`
        : `${Math.floor(diffSec / 3600)}h ago`;
  return stale ? `Last seen ${label}` : `Live · ${label}`;
}

function clampLat(lat: number): number {
  return Math.max(-85.05112878, Math.min(85.05112878, lat));
}

function projectMercatorWorld(lng: number, lat: number): { wx: number; wy: number } {
  const latRad = (clampLat(lat) * Math.PI) / 180;
  const wx = (lng + 180) / 360;
  const wy =
    (1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2;
  return { wx, wy };
}

function MapTileImage({
  zoom,
  x,
  y,
  left,
  top,
}: {
  zoom: number;
  x: number;
  y: number;
  left: number;
  top: number;
}) {
  const [stage, setStage] = useState<0 | 1 | 2>(0);

  const source: ImageURISource =
    stage === 0
      ? {
          uri: `https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/${zoom}/${y}/${x}`,
        }
      : stage === 1
        ? {
            uri: `https://a.tile.openstreetmap.fr/hot/${zoom}/${x}/${y}.png`,
          }
        : {
            uri: `${API_BASE_URL}/maps/tiles/${zoom}/${x}/${y}.png`,
            headers: { 'ngrok-skip-browser-warning': 'true' },
          };

  return (
    <Image
      source={source}
      fadeDuration={0}
      onError={() => {
        if (stage === 0) setStage(1);
        else if (stage === 1) setStage(2);
      }}
      style={{
        position: 'absolute',
        left,
        top,
        width: TILE_SIZE,
        height: TILE_SIZE,
      }}
    />
  );
}

/**
 * Dual-mode in-app OpenStreetMap viewer:
 * - Uses real cached/direct OpenStreetMap & Esri street tiles underneath an SVG
 *   Mercator route overlay inside Expo Go (0 native deps, Rs 0, no Chrome redirects).
 * - Supports pan + zoom interactive mode and clean full-screen expansion inside MediBridge.
 */
export function MediBridgeMap({
  pickupLat,
  pickupLng,
  pickupLabel,
  pickupType = 'HUB',
  dropLat,
  dropLng,
  dropLabel,
  riderLat,
  riderLng,
  lastLocationAt,
  locationStale,
  geometryCoordinates,
  distanceMeters,
  durationSeconds,
  routeSource = 'estimated_fallback',
  height = 165,
  compact = false,
  interactive = false,
  deliveryId,
  orderId,
  onOpenFullMap,
}: MediBridgeMapProps) {
  const { palette, mode } = useTheme();
  const [canvasWidth, setCanvasWidth] = useState(340);
  const [zoomDelta, setZoomDelta] = useState(0);
  const [panOffset, setPanOffset] = useState({ x: 0, y: 0 });
  const dragAnchorRef = useRef({ touchX: 0, touchY: 0, baseX: 0, baseY: 0 });

  const handleResponderGrant = (e: GestureResponderEvent) => {
    dragAnchorRef.current = {
      touchX: e.nativeEvent.pageX,
      touchY: e.nativeEvent.pageY,
      baseX: panOffset.x,
      baseY: panOffset.y,
    };
  };

  const handleResponderMove = (e: GestureResponderEvent) => {
    const dx = e.nativeEvent.pageX - dragAnchorRef.current.touchX;
    const dy = e.nativeEvent.pageY - dragAnchorRef.current.touchY;
    setPanOffset({
      x: dragAnchorRef.current.baseX + dx,
      y: dragAnchorRef.current.baseY + dy,
    });
  };

  const onMapLayout = (e: LayoutChangeEvent) => {
    const w = Math.round(e.nativeEvent.layout.width);
    if (w > 120 && Math.abs(w - canvasWidth) > 2) {
      setCanvasWidth(w);
    }
  };

  const mapLibreMod = useMemo(() => {
    try {
      if (NativeModules && (NativeModules as Record<string, unknown>).MLRNModule) {
        // eslint-disable-next-line @typescript-eslint/no-require-imports
        return require('@maplibre/maplibre-react-native').default;
      }
    } catch {
      return null;
    }
    return null;
  }, []);

  const lineCoords: [number, number][] = useMemo(() => {
    if (geometryCoordinates && geometryCoordinates.length >= 2) {
      return geometryCoordinates;
    }
    return [
      [pickupLng, pickupLat],
      [dropLng, dropLat],
    ];
  }, [geometryCoordinates, pickupLat, pickupLng, dropLat, dropLng]);

  const mercator = useMemo(() => {
    const W = canvasWidth;
    const H = height;
    const PAD = compact ? 40 : 58;

    const allPoints: [number, number][] = [
      ...lineCoords,
      [pickupLng, pickupLat],
      [dropLng, dropLat],
    ];
    if (riderLat != null && riderLng != null) {
      allPoints.push([riderLng, riderLat]);
    }

    const worlds = allPoints.map(([lng, lat]) => projectMercatorWorld(lng, lat));
    const minWx = Math.min(...worlds.map((p) => p.wx));
    const maxWx = Math.max(...worlds.map((p) => p.wx));
    const minWy = Math.min(...worlds.map((p) => p.wy));
    const maxWy = Math.max(...worlds.map((p) => p.wy));

    const spanWx = Math.max(0.00008, maxWx - minWx);
    const spanWy = Math.max(0.00008, maxWy - minWy);

    let fitZoom = 14;
    for (let z = 16; z >= 9; z--) {
      const wp = TILE_SIZE * Math.pow(2, z);
      if (spanWx * wp <= Math.max(60, W - PAD * 2) && spanWy * wp <= Math.max(60, H - PAD * 2)) {
        fitZoom = z;
        break;
      }
      fitZoom = z;
    }

    const zoom = Math.max(9, Math.min(18, fitZoom + zoomDelta));
    const worldPx = TILE_SIZE * Math.pow(2, zoom);
    const centerWx = (minWx + maxWx) / 2;
    const centerWy = (minWy + maxWy) / 2;
    const originX = centerWx * worldPx - W / 2 - panOffset.x;
    const originY = centerWy * worldPx - H / 2 - panOffset.y;

    const toPx = (lng: number, lat: number) => {
      const { wx, wy } = projectMercatorWorld(lng, lat);
      return {
        x: wx * worldPx - originX,
        y: wy * worldPx - originY,
      };
    };

    const maxTileIdx = Math.pow(2, zoom) - 1;
    const startTileX = Math.floor(originX / TILE_SIZE);
    const endTileX = Math.floor((originX + W) / TILE_SIZE);
    const startTileY = Math.max(0, Math.floor(originY / TILE_SIZE));
    const endTileY = Math.min(maxTileIdx, Math.floor((originY + H) / TILE_SIZE));

    const tiles: { key: string; zoom: number; x: number; y: number; left: number; top: number }[] = [];
    for (let ty = startTileY; ty <= endTileY; ty++) {
      for (let tx = startTileX; tx <= endTileX; tx++) {
        const wrappedTx = ((tx % (maxTileIdx + 1)) + (maxTileIdx + 1)) % (maxTileIdx + 1);
        tiles.push({
          key: `${zoom}-${wrappedTx}-${ty}`,
          zoom,
          x: wrappedTx,
          y: ty,
          left: tx * TILE_SIZE - originX,
          top: ty * TILE_SIZE - originY,
        });
      }
    }

    const pts = lineCoords.map(([lng, lat]) => toPx(lng, lat));
    const pathD = pts
      .map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
      .join(' ');
    const startPt = toPx(pickupLng, pickupLat);
    const endPt = toPx(dropLng, dropLat);
    const riderPt =
      riderLat != null && riderLng != null ? toPx(riderLng, riderLat) : null;

    return { W, H, zoom, tiles, pathD, startPt, endPt, riderPt };
  }, [
    canvasWidth,
    height,
    compact,
    lineCoords,
    pickupLat,
    pickupLng,
    dropLat,
    dropLng,
    riderLat,
    riderLng,
    zoomDelta,
    panOffset,
  ]);

  const routeGeoJson = useMemo(
    () => ({
      type: 'FeatureCollection' as const,
      features: [
        {
          type: 'Feature' as const,
          properties: {},
          geometry: {
            type: 'LineString' as const,
            coordinates: lineCoords,
          },
        },
      ],
    }),
    [lineCoords]
  );

  const boundsAll = useMemo(() => {
    const allLngs = [...lineCoords.map((c) => c[0]), pickupLng, dropLng];
    const allLats = [...lineCoords.map((c) => c[1]), pickupLat, dropLat];
    if (riderLat != null && riderLng != null) {
      allLats.push(riderLat);
      allLngs.push(riderLng);
    }
    return {
      sw: [Math.min(...allLngs) - 0.006, Math.min(...allLats) - 0.006] as [number, number],
      ne: [Math.max(...allLngs) + 0.006, Math.max(...allLats) + 0.006] as [number, number],
    };
  }, [lineCoords, pickupLng, pickupLat, dropLng, dropLat, riderLat, riderLng]);

  const canOpenInAppMap = Boolean(onOpenFullMap || deliveryId);

  const handleOpenInAppMap = () => {
    if (onOpenFullMap) {
      onOpenFullMap();
      return;
    }
    if (!deliveryId) return;
    router.push({
      pathname: '/live-map',
      params: {
        deliveryId,
        ...(orderId ? { orderId } : {}),
      },
    });
  };

  const renderOverlays = (mapEngine: string) => (
    <>
      {!interactive ? (
        <View
          style={[
            styles.overlayTop,
            {
              backgroundColor: palette.glassBackdrop,
              borderColor: palette.glassBorder,
            },
          ]}
        >
          <BlurView
            intensity={mode === 'dark' ? 28 : 44}
            tint={mode === 'dark' ? 'dark' : 'light'}
            style={StyleSheet.absoluteFill}
          />
          <Navigation size={13} color={palette.accentPrimary} />
          <Text style={[styles.badgeText, { color: palette.textPrimary }]}>
            {formatDistance(distanceMeters)} · {formatDuration(durationSeconds)}
          </Text>
          <Text style={[styles.sourceText, { color: palette.textMuted }]}>
            {mapEngine === 'MapLibre' ? 'MapLibre' : 'Street'} ·{' '}
            {routeSource === 'osrm' ? 'OSRM' : 'Route'}
          </Text>
        </View>
      ) : null}

      {interactive && mapEngine !== 'MapLibre' ? (
        <View style={styles.zoomControls}>
          <IconButton
            accessibilityLabel="Zoom in map"
            variant="glass"
            size="sm"
            onPress={() => setZoomDelta((z) => Math.min(4, z + 1))}
            icon={<Plus size={16} color={palette.textPrimary} />}
          />
          <IconButton
            accessibilityLabel="Zoom out map"
            variant="glass"
            size="sm"
            onPress={() => setZoomDelta((z) => Math.max(-3, z - 1))}
            icon={<Minus size={16} color={palette.textPrimary} />}
          />
          <IconButton
            accessibilityLabel="Recenter route"
            variant="glass"
            size="sm"
            onPress={() => {
              setZoomDelta(0);
              setPanOffset({ x: 0, y: 0 });
            }}
            icon={<LocateFixed size={15} color={palette.accentPrimary} />}
          />
        </View>
      ) : null}

      <View style={styles.overlayBottomRow}>
        <View
          style={[
            styles.overlayBottom,
            {
              backgroundColor: palette.glassBackdrop,
              borderColor: palette.glassBorder,
            },
          ]}
        >
          <Radio
            size={12}
            color={locationStale ? palette.statusWarning : palette.accentPrimary}
          />
          <Text
            style={[
              styles.freshText,
              { color: locationStale ? palette.statusWarning : palette.textSecondary },
            ]}
            numberOfLines={1}
          >
            {formatFreshness(lastLocationAt, locationStale)}
          </Text>
        </View>

        {!interactive && canOpenInAppMap ? (
          <Pressable
            accessibilityRole="button"
            onPress={handleOpenInAppMap}
            style={({ pressed }) => [
              styles.dirChip,
              {
                backgroundColor: palette.accentPrimary,
                borderColor: 'rgba(255,255,255,0.2)',
                opacity: pressed ? 0.9 : 1,
              },
            ]}
          >
            <Maximize2 size={12} color={palette.accentPrimaryText} />
            <Text style={[styles.freshText, { color: palette.accentPrimaryText }]}>
              Live Map
            </Text>
          </Pressable>
        ) : null}
      </View>
    </>
  );

  const renderMapViewport = () => {
    if (mapLibreMod) {
      const MapLibreGL = mapLibreMod;
      const styleUrl =
        mode === 'dark'
          ? 'https://tiles.openfreemap.org/styles/dark'
          : 'https://tiles.openfreemap.org/styles/positron';

      return (
        <View style={{ height }}>
          <MapLibreGL.MapView style={StyleSheet.absoluteFill} mapStyle={styleUrl}>
            <MapLibreGL.Camera
              bounds={boundsAll}
              padding={{ paddingTop: 48, paddingBottom: 48, paddingLeft: 32, paddingRight: 32 }}
            />
            <MapLibreGL.ShapeSource id="routeSource" shape={routeGeoJson}>
              <MapLibreGL.LineLayer
                id="routeLine"
                style={{
                  lineColor: palette.accentPrimary,
                  lineWidth: 4,
                  lineCap: 'round',
                  lineJoin: 'round',
                }}
              />
            </MapLibreGL.ShapeSource>
            <MapLibreGL.PointAnnotation id="pickup" coordinate={[pickupLng, pickupLat]}>
              <View style={[styles.pinDot, { backgroundColor: palette.statusInfo }]} />
            </MapLibreGL.PointAnnotation>
            <MapLibreGL.PointAnnotation id="drop" coordinate={[dropLng, dropLat]}>
              <View style={[styles.pinDot, { backgroundColor: palette.accentPrimary }]} />
            </MapLibreGL.PointAnnotation>
            {riderLat != null && riderLng != null ? (
              <MapLibreGL.PointAnnotation id="rider" coordinate={[riderLng, riderLat]}>
                <View style={[styles.riderDot, { backgroundColor: palette.statusWarning }]} />
              </MapLibreGL.PointAnnotation>
            ) : null}
          </MapLibreGL.MapView>
          {renderOverlays('MapLibre')}
        </View>
      );
    }

    return (
      <View
        onLayout={onMapLayout}
        onStartShouldSetResponder={() => interactive}
        onMoveShouldSetResponder={() => interactive}
        onResponderGrant={interactive ? handleResponderGrant : undefined}
        onResponderMove={interactive ? handleResponderMove : undefined}
        style={[
          styles.tileCanvas,
          {
            height,
            backgroundColor: mode === 'dark' ? '#0C1B18' : '#E7F0EA',
          },
        ]}
      >
        {mercator.tiles.map((t) => (
          <MapTileImage
            key={t.key}
            zoom={t.zoom}
            x={t.x}
            y={t.y}
            left={t.left}
            top={t.top}
          />
        ))}

        {mode === 'dark' ? (
          <View
            pointerEvents="none"
            style={[
              StyleSheet.absoluteFill,
              { backgroundColor: 'rgba(8, 22, 19, 0.36)' },
            ]}
          />
        ) : null}

        <Svg width={mercator.W} height={mercator.H} style={StyleSheet.absoluteFill} pointerEvents="none">
          <Defs>
            <LinearGradient id="routeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <Stop
                offset="0%"
                stopColor={mode === 'dark' ? '#38BDF8' : '#00578A'}
                stopOpacity="1"
              />
              <Stop
                offset="100%"
                stopColor={mode === 'dark' ? '#16C784' : '#004341'}
                stopOpacity="1"
              />
            </LinearGradient>
          </Defs>

          <Path
            d={mercator.pathD}
            stroke={mode === 'dark' ? 'rgba(144, 210, 206, 0.36)' : 'rgba(0, 67, 65, 0.24)'}
            strokeWidth="10"
            strokeLinecap="round"
            fill="none"
          />
          <Path
            d={mercator.pathD}
            stroke="url(#routeGrad)"
            strokeWidth="4.5"
            strokeLinecap="round"
            fill="none"
          />
        </Svg>

        {/* Distinct Labeled Map Pins: Pickup (Hub/Partner), Customer Drop, and Live Rider */}
        <View
          pointerEvents="none"
          style={[
            styles.markerWrap,
            {
              left: mercator.startPt.x - 36,
              top: mercator.startPt.y - 16,
            },
          ]}
        >
          <View style={[styles.markerBadge, { backgroundColor: '#00578A' }]}>
            {pickupType === 'HUB' ? (
              <Warehouse size={12} color="#FFFFFF" />
            ) : (
              <Store size={12} color="#FFFFFF" />
            )}
          </View>
          <View style={styles.markerTag}>
            <Text style={styles.markerTagText} numberOfLines={1}>
              {pickupType === 'HUB' ? 'Hub' : 'Partner'}
            </Text>
          </View>
        </View>

        <View
          pointerEvents="none"
          style={[
            styles.markerWrap,
            {
              left: mercator.endPt.x - 42,
              top: mercator.endPt.y - 16,
            },
          ]}
        >
          <View style={[styles.markerBadge, { backgroundColor: '#004341' }]}>
            <MapPin size={12} color="#FFFFFF" />
          </View>
          <View style={styles.markerTag}>
            <Text style={styles.markerTagText} numberOfLines={1}>
              Customer
            </Text>
          </View>
        </View>

        {mercator.riderPt ? (
          <View
            pointerEvents="none"
            style={[
              styles.markerWrap,
              {
                left: mercator.riderPt.x - 34,
                top: mercator.riderPt.y - 20,
              },
            ]}
          >
            <View
              style={[
                styles.riderHalo,
                {
                  backgroundColor: locationStale
                    ? 'rgba(155, 69, 0, 0.25)'
                    : 'rgba(194, 77, 34, 0.28)',
                },
              ]}
            >
              <View style={[styles.markerBadge, { backgroundColor: '#C24D22' }]}>
                <Bike size={13} color="#FFFFFF" />
              </View>
            </View>
            <View style={[styles.markerTag, { backgroundColor: '#C24D22' }]}>
              <Text style={[styles.markerTagText, { color: '#FFFFFF' }]} numberOfLines={1}>
                Rider
              </Text>
            </View>
          </View>
        ) : null}

        {!interactive && canOpenInAppMap ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Open full-screen in-app map"
            onPress={handleOpenInAppMap}
            style={StyleSheet.absoluteFill}
          />
        ) : null}

        {renderOverlays('OSM')}
      </View>
    );
  };

  if (interactive) {
    return <View style={styles.interactiveRoot}>{renderMapViewport()}</View>;
  }

  return (
    <View
      style={[
        styles.wrapper,
        {
          borderColor: palette.borderSubtle,
          backgroundColor: palette.surfaceGlass,
        },
        Platform.OS === 'ios'
          ? {
              shadowColor: '#181C1A',
              shadowOffset: { width: 0, height: 2 },
              shadowOpacity: 0.05,
              shadowRadius: 8,
            }
          : { elevation: 1 },
      ]}
    >
      {renderMapViewport()}

      {!compact ? (
        <View style={[styles.legendBar, { borderTopColor: palette.divider }]}>
          <View style={styles.legendItem}>
            {pickupType === 'HUB' ? (
              <Warehouse size={13} color={palette.statusInfo} />
            ) : (
              <Store size={13} color={palette.statusInfo} />
            )}
            <Text style={[styles.legendText, { color: palette.textPrimary }]} numberOfLines={1}>
              Pickup: {pickupLabel}
            </Text>
          </View>
          <View style={styles.legendItem}>
            <MapPin size={13} color={palette.accentPrimary} />
            <Text style={[styles.legendText, { color: palette.textPrimary }]} numberOfLines={1}>
              Drop: {dropLabel}
            </Text>
          </View>
          {riderLat != null && riderLng != null ? (
            <View style={styles.legendItem}>
              <Clock size={12} color={palette.textMuted} />
              <Text style={[styles.coordText, { color: palette.textMuted }]}>
                Rider GPS: {riderLat.toFixed(4)}, {riderLng.toFixed(4)}
              </Text>
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  interactiveRoot: {
    flex: 1,
  },
  wrapper: {
    borderRadius: RADII.lg,
    borderWidth: 1,
    overflow: 'hidden',
  },
  tileCanvas: {
    position: 'relative',
    overflow: 'hidden',
  },
  overlayTop: {
    position: 'absolute',
    top: SPACING.sm,
    left: SPACING.sm,
    right: SPACING.sm,
    borderRadius: RADII.control,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 7,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    overflow: 'hidden',
  },
  overlayBottomRow: {
    position: 'absolute',
    bottom: SPACING.sm,
    left: SPACING.sm,
    right: SPACING.sm,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  overlayBottom: {
    borderRadius: RADII.pill,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 5,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    flexShrink: 1,
  },
  dirChip: {
    borderRadius: RADII.control,
    borderWidth: 1,
    paddingHorizontal: 11,
    paddingVertical: 6,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  zoomControls: {
    position: 'absolute',
    right: SPACING.md,
    top: '42%',
    gap: SPACING.sm,
  },
  badgeText: {
    ...TYPOGRAPHY.caption,
    fontWeight: '700',
    flex: 1,
    fontVariant: ['tabular-nums'],
  },
  sourceText: { ...TYPOGRAPHY.micro },
  freshText: {
    ...TYPOGRAPHY.micro,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  legendBar: {
    borderTopWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    gap: 4,
  },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  legendText: { ...TYPOGRAPHY.caption, flex: 1 },
  coordText: { ...TYPOGRAPHY.micro, fontVariant: ['tabular-nums'] },
  pinDot: {
    width: 14,
    height: 14,
    borderRadius: 7,
    borderWidth: 2,
    borderColor: '#FFFFFF',
  },
  riderDot: {
    width: 16,
    height: 16,
    borderRadius: 8,
    borderWidth: 2,
    borderColor: '#FFFFFF',
  },
  markerWrap: {
    position: 'absolute',
    width: 76,
    alignItems: 'center',
    gap: 2,
  },
  riderHalo: {
    padding: 4,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  markerBadge: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 3,
    elevation: 3,
  },
  markerTag: {
    backgroundColor: 'rgba(255, 255, 255, 0.94)',
    paddingHorizontal: 6,
    paddingVertical: 1.5,
    borderRadius: 6,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: 'rgba(24, 28, 26, 0.16)',
  },
  markerTagText: {
    color: '#181C1A',
    fontSize: 9.5,
    fontWeight: '800',
    letterSpacing: 0.2,
  },
});
