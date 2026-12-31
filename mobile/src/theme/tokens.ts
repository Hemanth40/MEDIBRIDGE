export type ThemeMode = 'dark' | 'light';

export interface MediBridgePalette {
  bgCanvas: string;
  bgGradientTop: string;
  bgGradientMid: string;
  bgGradientBottom: string;
  ambientGlowPrimary: string;
  ambientGlowSecondary: string;
  surfaceGlass: string;
  surfaceGlassStrong: string;
  glassBackdrop: string;
  glassBorder: string;
  surfaceLow: string;
  surfaceContainer: string;
  surfaceHigh: string;
  surfaceHighest: string;
  inverseSurface: string;
  inverseOnSurface: string;
  inverseMuted: string;
  inversePrimary: string;
  glassSheenTop: string;
  glassSheenBottom: string;
  glassTopHighlight: string;
  surfaceSpecularHighlight: string;
  buttonSpecularHighlight: string;
  surfaceInput: string;
  surfaceSubtle: string;
  skeletonFill: string;
  divider: string;
  borderSubtle: string;
  borderStrong: string;
  accentPrimary: string;
  accentPrimaryPressed: string;
  primaryGradientStart: string;
  primaryGradientEnd: string;
  accentPrimaryText: string;
  accentText: string;
  accentSoft: string;
  secondary: string;
  secondaryGradientStart: string;
  secondaryGradientEnd: string;
  secondarySoft: string;
  secondaryText: string;
  tertiary: string;
  tertiarySoft: string;
  tertiaryText: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  statusSuccess: string;
  statusSuccessSoft: string;
  statusWarning: string;
  statusWarningSoft: string;
  statusDanger: string;
  statusDangerSoft: string;
  dangerGlassBg: string;
  dangerGlassBorder: string;
  statusInfo: string;
  statusInfoSoft: string;
  tabBarBg: string;
}

export const LIGHT_PALETTE: MediBridgePalette = {
  bgCanvas: '#FAF8F5',
  bgGradientTop: '#FAF8F5',
  bgGradientMid: '#F5F2EC',
  bgGradientBottom: '#EDE9E0',
  ambientGlowPrimary: 'rgba(15, 92, 89, 0.08)',
  ambientGlowSecondary: 'rgba(162, 62, 24, 0.06)',
  surfaceGlass: '#FFFFFF',
  surfaceGlassStrong: 'rgba(255, 255, 255, 0.88)',
  glassBackdrop: 'rgba(255, 255, 255, 0.80)',
  glassBorder: 'rgba(24, 28, 26, 0.07)',
  surfaceLow: '#F4F1EC',
  surfaceContainer: '#EDEAE3',
  surfaceHigh: '#E5E2DA',
  surfaceHighest: '#DDD9D0',
  inverseSurface: '#0E2421',
  inverseOnSurface: '#F4F1EC',
  inverseMuted: '#9FB3AF',
  inversePrimary: '#90D2CE',
  glassSheenTop: 'rgba(255, 255, 255, 0.92)',
  glassSheenBottom: 'rgba(255, 255, 255, 0.45)',
  glassTopHighlight: 'rgba(255, 255, 255, 0.94)',
  surfaceSpecularHighlight: 'rgba(255, 255, 255, 0.92)',
  buttonSpecularHighlight: 'rgba(255, 255, 255, 0.24)',
  surfaceInput: '#F6F4EF',
  surfaceSubtle: '#F2EFE9',
  skeletonFill: '#E6E2D9',
  divider: 'rgba(24, 28, 26, 0.08)',
  borderSubtle: 'rgba(24, 28, 26, 0.08)',
  borderStrong: 'rgba(0, 67, 65, 0.24)',
  accentPrimary: '#004341',
  accentPrimaryPressed: '#0F5C59',
  primaryGradientStart: '#0F5C59',
  primaryGradientEnd: '#004341',
  accentPrimaryText: '#FFFFFF',
  accentText: '#004341',
  accentSoft: 'rgba(0, 67, 65, 0.09)',
  secondary: '#A23E18',
  secondaryGradientStart: '#C04E22',
  secondaryGradientEnd: '#A23E18',
  secondarySoft: '#FFDBCF',
  secondaryText: '#5C1900',
  tertiary: '#00405D',
  tertiarySoft: '#C8E6FF',
  tertiaryText: '#001E2F',
  textPrimary: '#181C1A',
  textSecondary: '#444845',
  textMuted: '#6F7978',
  statusSuccess: '#006C47',
  statusSuccessSoft: '#D8F5E5',
  statusWarning: '#9B4500',
  statusWarningSoft: '#FFEDE0',
  statusDanger: '#BA1A1A',
  statusDangerSoft: 'rgba(186, 26, 26, 0.09)',
  dangerGlassBg: 'rgba(186, 26, 26, 0.07)',
  dangerGlassBorder: 'rgba(186, 26, 26, 0.20)',
  statusInfo: '#00405D',
  statusInfoSoft: '#DCEFFD',
  tabBarBg: 'rgba(255, 255, 255, 0.86)',
};

export const DARK_PALETTE: MediBridgePalette = {
  bgCanvas: '#0E1311',
  bgGradientTop: '#101513',
  bgGradientMid: '#0D1210',
  bgGradientBottom: '#0A0E0C',
  ambientGlowPrimary: 'rgba(144, 210, 206, 0.10)',
  ambientGlowSecondary: 'rgba(255, 181, 156, 0.08)',
  surfaceGlass: '#181E1C',
  surfaceGlassStrong: 'rgba(28, 35, 32, 0.88)',
  glassBackdrop: 'rgba(26, 32, 30, 0.78)',
  glassBorder: 'rgba(255, 255, 255, 0.10)',
  surfaceLow: '#141917',
  surfaceContainer: '#1D2321',
  surfaceHigh: '#252C29',
  surfaceHighest: '#2F3633',
  inverseSurface: '#132623',
  inverseOnSurface: '#E5E9E6',
  inverseMuted: '#9FB3AF',
  inversePrimary: '#90D2CE',
  glassSheenTop: 'rgba(255, 255, 255, 0.10)',
  glassSheenBottom: 'rgba(255, 255, 255, 0.02)',
  glassTopHighlight: 'rgba(255, 255, 255, 0.14)',
  surfaceSpecularHighlight: 'rgba(255, 255, 255, 0.12)',
  buttonSpecularHighlight: 'rgba(255, 255, 255, 0.36)',
  surfaceInput: '#161C1A',
  surfaceSubtle: '#1B211F',
  skeletonFill: '#242B28',
  divider: 'rgba(255, 255, 255, 0.08)',
  borderSubtle: 'rgba(255, 255, 255, 0.09)',
  borderStrong: 'rgba(144, 210, 206, 0.34)',
  accentPrimary: '#90D2CE',
  accentPrimaryPressed: '#75BDB9',
  primaryGradientStart: '#A6DFDC',
  primaryGradientEnd: '#7AC2BE',
  accentPrimaryText: '#003533',
  accentText: '#90D2CE',
  accentSoft: 'rgba(144, 210, 206, 0.14)',
  secondary: '#FFB59C',
  secondaryGradientStart: '#FFC6B2',
  secondaryGradientEnd: '#F29A7C',
  secondarySoft: 'rgba(162, 62, 24, 0.28)',
  secondaryText: '#FFDBCF',
  tertiary: '#8FCEFA',
  tertiarySoft: 'rgba(0, 64, 93, 0.34)',
  tertiaryText: '#C8E6FF',
  textPrimary: '#E3E7E4',
  textSecondary: '#B3BFBD',
  textMuted: '#7E8A88',
  statusSuccess: '#72DAA6',
  statusSuccessSoft: 'rgba(0, 108, 71, 0.24)',
  statusWarning: '#FFB68E',
  statusWarningSoft: 'rgba(155, 69, 0, 0.26)',
  statusDanger: '#FFB4AB',
  statusDangerSoft: 'rgba(186, 26, 26, 0.22)',
  dangerGlassBg: 'rgba(255, 180, 171, 0.11)',
  dangerGlassBorder: 'rgba(255, 180, 171, 0.24)',
  statusInfo: '#8FCEFA',
  statusInfoSoft: 'rgba(0, 64, 93, 0.28)',
  tabBarBg: 'rgba(20, 25, 23, 0.88)',
};

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 28,
  xxxl: 36,
} as const;

export const RADII = {
  sm: 8,
  control: 12,
  md: 12,
  buttonLg: 14,
  lg: 16,
  xl: 20,
  dock: 24,
  pill: 999,
} as const;

export const TYPOGRAPHY = {
  display: {
    fontSize: 28,
    fontWeight: '700' as const,
    lineHeight: 34,
    letterSpacing: -0.4,
  },
  h1: {
    fontSize: 24,
    fontWeight: '700' as const,
    lineHeight: 30,
    letterSpacing: -0.3,
  },
  h2: {
    fontSize: 20,
    fontWeight: '600' as const,
    lineHeight: 26,
    letterSpacing: -0.2,
  },
  title: {
    fontSize: 16,
    fontWeight: '600' as const,
    lineHeight: 22,
    letterSpacing: -0.1,
  },
  bodyMedium: {
    fontSize: 15,
    fontWeight: '500' as const,
    lineHeight: 22,
  },
  body: {
    fontSize: 14,
    fontWeight: '400' as const,
    lineHeight: 20,
  },
  caption: {
    fontSize: 12,
    fontWeight: '500' as const,
    lineHeight: 16,
  },
  micro: {
    fontSize: 11,
    fontWeight: '700' as const,
    lineHeight: 14,
    letterSpacing: 0.4,
  },
} as const;
