import React from 'react';
import { Platform, Pressable, Share, StyleSheet, Text, View } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { CheckCircle2, Mail, Phone, Share2 } from 'lucide-react-native';
import { useTheme } from '../../theme/ThemeContext';
import { RADII, SPACING, TYPOGRAPHY } from '../../theme/tokens';

interface RoleIdentityCardProps {
  roleLabel: string;
  fullName: string;
  email: string;
  phone: string;
  verifiedLabel?: string;
  credentialCode?: string;
  credentialSubtitle?: string;
  leftIcon?: React.ReactNode;
}

export function RoleIdentityCard({
  roleLabel,
  fullName,
  email,
  phone,
  verifiedLabel,
  credentialCode,
  credentialSubtitle,
  leftIcon,
}: RoleIdentityCardProps) {
  const { palette, mode } = useTheme();

  const initials = fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? '')
    .join('');

  const handleShare = () => {
    void Share.share({
      message: `${fullName} · ${roleLabel}${credentialCode ? `\nCredential: ${credentialCode}` : ''}\nEmail: ${email}\nPhone: ${phone}`,
    });
  };

  return (
    <View
      style={[
        styles.card,
        {
          borderColor:
            mode === 'dark'
              ? 'rgba(144, 210, 206, 0.22)'
              : 'rgba(255, 255, 255, 0.14)',
        },
        Platform.OS === 'ios'
          ? {
              shadowColor: mode === 'dark' ? '#000000' : '#0B211E',
              shadowOffset: { width: 0, height: 10 },
              shadowOpacity: mode === 'dark' ? 0.35 : 0.18,
              shadowRadius: 20,
            }
          : styles.androidShadow,
      ]}
    >
      <LinearGradient
        colors={
          mode === 'dark'
            ? ['#122623', '#193530', '#10211F']
            : ['#0B211E', '#13312C', '#0A1C1A']
        }
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={StyleSheet.absoluteFill}
      />

      <View
        pointerEvents="none"
        style={[
          styles.specularEdge,
          { backgroundColor: 'rgba(255, 255, 255, 0.18)' },
        ]}
      />

      <View pointerEvents="none" style={styles.ambientHighlight} />

      <View style={styles.eyebrowRow}>
        <Text style={[TYPOGRAPHY.micro, styles.roleEyebrow, { color: palette.inversePrimary }]}>
          {roleLabel}
        </Text>
        {verifiedLabel ? (
          <View style={styles.verifiedBadge}>
            <CheckCircle2 size={11} color="#72DAA6" />
            <Text style={styles.verifiedText}>{verifiedLabel}</Text>
          </View>
        ) : null}
      </View>

      <View style={styles.identityRow}>
        <View style={styles.avatar}>
          {leftIcon ?? (
            <Text style={[styles.initials, { color: palette.inversePrimary }]}>
              {initials || 'MB'}
            </Text>
          )}
        </View>

        <View style={styles.identityCol}>
          <Text
            style={[TYPOGRAPHY.h2, styles.name, { color: palette.inverseOnSurface }]}
            numberOfLines={2}
          >
            {fullName}
          </Text>
          <View style={styles.contactStack}>
            <View style={styles.contactRow}>
              <Mail size={13} color={palette.inverseMuted} />
              <Text
                style={[TYPOGRAPHY.caption, styles.contactText, { color: palette.inverseOnSurface }]}
                numberOfLines={1}
              >
                {email}
              </Text>
            </View>
            <View style={styles.contactRow}>
              <Phone size={13} color={palette.inverseMuted} />
              <Text
                style={[TYPOGRAPHY.caption, styles.contactText, { color: palette.inverseOnSurface }]}
                numberOfLines={1}
              >
                {phone}
              </Text>
            </View>
          </View>
        </View>
      </View>

      {credentialCode ? (
        <View style={styles.credentialBox}>
          <View style={styles.credentialCol}>
            <Text
              style={[styles.credentialCode, { color: palette.inversePrimary }]}
              numberOfLines={1}
            >
              {credentialCode}
            </Text>
            {credentialSubtitle ? (
              <Text
                style={[TYPOGRAPHY.caption, styles.credentialSub, { color: palette.inverseMuted }]}
                numberOfLines={1}
              >
                {credentialSubtitle}
              </Text>
            ) : null}
          </View>
          <Pressable
            onPress={handleShare}
            style={({ pressed }) => [
              styles.shareBtn,
              { opacity: pressed ? 0.78 : 1 },
            ]}
            accessibilityLabel="Share digital pass"
          >
            <Share2 size={13} color={palette.inverseOnSurface} />
            <Text style={[styles.shareText, { color: palette.inverseOnSurface }]}>
              Share
            </Text>
          </Pressable>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderRadius: RADII.xl,
    borderWidth: 1,
    padding: SPACING.xl,
    marginBottom: SPACING.lg,
    gap: SPACING.md,
    overflow: 'hidden',
  },
  specularEdge: {
    position: 'absolute',
    top: 0,
    left: 1,
    right: 1,
    height: 1,
  },
  ambientHighlight: {
    position: 'absolute',
    top: -40,
    right: -30,
    width: 140,
    height: 140,
    borderRadius: 70,
    backgroundColor: 'rgba(144, 210, 206, 0.12)',
  },
  androidShadow: {
    elevation: 4,
  },
  eyebrowRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: SPACING.sm,
  },
  roleEyebrow: {
    fontWeight: '700',
    letterSpacing: 0.9,
    textTransform: 'uppercase',
    flexShrink: 1,
  },
  verifiedBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADII.pill,
    borderWidth: 1,
    borderColor: 'rgba(114, 218, 166, 0.28)',
    backgroundColor: 'rgba(114, 218, 166, 0.12)',
  },
  verifiedText: {
    color: '#72DAA6',
    fontSize: 10.5,
    fontWeight: '700',
    letterSpacing: 0.3,
  },
  identityRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.md,
  },
  avatar: {
    width: 50,
    height: 50,
    borderRadius: 15,
    borderWidth: 1,
    borderColor: 'rgba(144, 210, 206, 0.24)',
    backgroundColor: 'rgba(144, 210, 206, 0.12)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  initials: {
    fontSize: 17,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  identityCol: {
    flex: 1,
    minWidth: 0,
    gap: 5,
  },
  name: {
    fontSize: 20,
    lineHeight: 25,
    letterSpacing: -0.25,
  },
  contactStack: {
    gap: 3,
  },
  contactRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  contactText: {
    opacity: 0.88,
    flex: 1,
  },
  credentialBox: {
    borderRadius: RADII.control,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.12)',
    backgroundColor: 'rgba(255, 255, 255, 0.07)',
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm + 2,
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
  },
  credentialCol: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  credentialCode: {
    fontSize: 12.5,
    fontWeight: '700',
    letterSpacing: 0.5,
    fontVariant: ['tabular-nums'],
  },
  credentialSub: {
    fontSize: 11.5,
  },
  shareBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    height: 32,
    paddingHorizontal: 11,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    backgroundColor: 'rgba(255, 255, 255, 0.11)',
  },
  shareText: {
    fontSize: 12,
    fontWeight: '600',
  },
});
