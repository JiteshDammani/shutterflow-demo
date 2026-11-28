// Design tokens for ShutterFlow. Light theme only. Keys match the "color" block of /app/design_guidelines.json.
// Plain key = background; its `on` partner = text/icon on top of it.
import { useMemo } from "react";
import { Appearance, StyleSheet, useColorScheme } from "react-native";

export type ColorScheme = "light" | "dark";

const light = {
  surface: "#FAFAFA",
  onSurface: "#18181B",
  surfaceSecondary: "#FFFFFF",
  onSurfaceSecondary: "#27272A",
  surfaceTertiary: "#F0F0F2",
  onSurfaceTertiary: "#3F3F46",
  surfaceInverse: "#18181B",
  onSurfaceInverse: "#FAFAFA",
  muted: "#71717A",

  brand: "#18181B",
  onBrand: "#FAFAFA",
  brandPrimary: "#18181B",
  onBrandPrimary: "#FAFAFA",
  brandSecondary: "#3F3F46",
  onBrandSecondary: "#FAFAFA",
  brandTertiary: "#E4E4E7",
  onBrandTertiary: "#18181B",
  // Aperture amber: the single sharp accent from the logo
  accent: "#E8A33D",
  onAccent: "#18181B",
  accentSoft: "#FBF0DC",
  onAccentSoft: "#6B4A10",

  success: "#2E523A",
  onSuccess: "#FFFFFF",
  successSoft: "#E3EFE6",
  warning: "#7C5E10",
  onWarning: "#FFFFFF",
  warningSoft: "#F6EDD3",
  error: "#7F1D1D",
  onError: "#FFFFFF",
  errorSoft: "#F6E1E1",
  info: "#27272A",
  onInfo: "#FFFFFF",

  border: "#E4E4E7",
  borderStrong: "#D4D4D8",
  divider: "#F0F0F2",
  overlay: "rgba(24,24,27,0.45)",
};

export type ThemeColors = typeof light;

export const fonts = {
  regular: "PJS-Regular",
  semibold: "PJS-SemiBold",
  bold: "PJS-Bold",
  heavy: "PJS-ExtraBold",
};
export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 };
export const radius = { sm: 6, md: 12, lg: 20, pill: 999 };

export const defaultScheme = "light" satisfies ColorScheme;
export const themes: { light: ThemeColors; dark?: ThemeColors } = { light };
export const colors = light;

export function setColorScheme(scheme: ColorScheme | null) {
  Appearance.setColorScheme?.(scheme ?? "unspecified");
}
setColorScheme?.(themes.dark ? null : defaultScheme);

export function useTheme(): { scheme: ColorScheme; colors: ThemeColors } {
  const system = useColorScheme();
  const scheme: ColorScheme = (system === "light" || system === "dark") && themes[system] ? system : defaultScheme;
  return { scheme, colors: themes[scheme] ?? themes.light };
}

export function makeStyles<T extends StyleSheet.NamedStyles<T> | StyleSheet.NamedStyles<any>>(
  factory: (colors: ThemeColors) => T & StyleSheet.NamedStyles<any>,
): () => T {
  return function useStyles(): T {
    const { colors } = useTheme();
    return useMemo(() => StyleSheet.create(factory(colors)), [colors]);
  };
}
