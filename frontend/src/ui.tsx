import DateTimePicker, { DateTimePickerAndroid } from "@react-native-community/datetimepicker";
import Ionicons from "@react-native-vector-icons/ionicons";
import { useRouter } from "expo-router";
import React, { useMemo, useState } from "react";
import {
  ActivityIndicator, Modal, Platform, Pressable, RefreshControl, ScrollView, StyleProp, StyleSheet, Text, TextInput, TextStyle, View, ViewStyle,
} from "react-native";
import { KeyboardAvoidingView, KeyboardAwareScrollView } from "react-native-keyboard-controller";
import Animated, { FadeInDown } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fmtDate, fmtTime, fromISO, toISO } from "@/src/hooks";
import { fonts, makeStyles, radius, spacing, useTheme } from "@/src/theme";

export type IconName = React.ComponentProps<typeof Ionicons>["name"];
export const Icon = ({ name, size = 20, color }: { name: IconName; size?: number; color?: string }) => {
  const { colors } = useTheme();
  return <Ionicons name={name} size={size} color={color ?? colors.onSurface} />;
};

type TVariant = "h1" | "h2" | "h3" | "body" | "label" | "caption" | "mono";
export function T({ v = "body", style, children, color, numberOfLines, testID }: { v?: TVariant; style?: StyleProp<TextStyle>; children: React.ReactNode; color?: string; numberOfLines?: number; testID?: string }) {
  const s = useStyles();
  return (
    <Text testID={testID} numberOfLines={numberOfLines} style={[s[v], color ? { color } : null, style]}>
      {children}
    </Text>
  );
}

/** Screen with sticky header. `tab` screens get no back button. */
export function Screen({
  title, subtitle, back = true, right, children, scroll = true, onRefresh, refreshing = false, footer, testID, padBottom = true,
}: {
  title: string; subtitle?: string; back?: boolean; right?: React.ReactNode; children: React.ReactNode; scroll?: boolean;
  onRefresh?: () => void; refreshing?: boolean; footer?: React.ReactNode; testID?: string; padBottom?: boolean;
}) {
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const router = useRouter();
  const { colors } = useTheme();
  const bottom = padBottom ? insets.bottom : 0;
  return (
    <View style={s.screen} testID={testID}>
      <View style={[s.header, { paddingTop: insets.top + spacing.sm }]}>
        {back && (
          <Pressable testID="header-back-button" onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))} style={s.iconBtn} hitSlop={8}>
            <Icon name="arrow-back" size={22} />
          </Pressable>
        )}
        <View style={{ flex: 1 }}>
          <T v="h2" numberOfLines={1}>{title}</T>
          {subtitle ? <T v="caption" numberOfLines={1}>{subtitle}</T> : null}
        </View>
        {right}
      </View>
      {scroll ? (
        <KeyboardAwareScrollView
          bottomOffset={80}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: spacing.lg, paddingBottom: (footer ? spacing.lg : bottom + spacing.xl), gap: spacing.md }}
          refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.brand} colors={[colors.brand]} /> : undefined}
        >
          {children}
        </KeyboardAwareScrollView>
      ) : (
        <View style={{ flex: 1 }}>{children}</View>
      )}
      {footer ? <View style={[s.footer, { paddingBottom: bottom + spacing.md }]}>{footer}</View> : null}
    </View>
  );
}

export function Button({
  title, onPress, variant = "primary", icon, loading, disabled, testID, style, small,
}: {
  title: string; onPress?: () => void; variant?: "primary" | "secondary" | "ghost" | "danger" | "accent"; icon?: IconName; loading?: boolean;
  disabled?: boolean; testID?: string; style?: StyleProp<ViewStyle>; small?: boolean;
}) {
  const { colors } = useTheme();
  const map = {
    primary: [colors.brandPrimary, colors.onBrandPrimary, colors.brandPrimary],
    secondary: [colors.surfaceSecondary, colors.onSurface, colors.borderStrong],
    ghost: ["transparent", colors.onSurface, "transparent"],
    danger: [colors.errorSoft, colors.error, colors.errorSoft],
    accent: [colors.accent, colors.onAccent, colors.accent],
  } as const;
  const [bg, fg, bd] = map[variant];
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        { backgroundColor: bg, borderColor: bd, borderWidth: 1, minHeight: small ? 36 : 48, borderRadius: radius.md, paddingHorizontal: small ? spacing.md : spacing.lg,
          flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.sm, opacity: disabled ? 0.45 : pressed ? 0.8 : 1, transform: [{ scale: pressed ? 0.98 : 1 }] },
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} size="small" /> : icon ? <Icon name={icon} size={small ? 16 : 18} color={fg} /> : null}
      <Text style={{ color: fg, fontFamily: fonts.semibold, fontSize: small ? 13 : 15 }}>{title}</Text>
    </Pressable>
  );
}

export function IconButton({ name, onPress, testID, color }: { name: IconName; onPress: () => void; testID: string; color?: string }) {
  const s = useStyles();
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [s.iconBtn, pressed && { opacity: 0.6 }]} hitSlop={6}>
      <Icon name={name} size={22} color={color} />
    </Pressable>
  );
}

export function Field({
  label, value, onChangeText, placeholder, keyboardType, multiline, error, testID, hint, editable = true, autoCapitalize,
}: {
  label: string; value: string; onChangeText: (t: string) => void; placeholder?: string; keyboardType?: "default" | "numeric" | "phone-pad" | "email-address" | "url" | "decimal-pad";
  multiline?: boolean; error?: string; testID?: string; hint?: string; editable?: boolean; autoCapitalize?: "none" | "sentences" | "words";
}) {
  const s = useStyles();
  const { colors } = useTheme();
  const [focus, setFocus] = useState(false);
  return (
    <View style={{ gap: spacing.xs }}>
      <T v="label">{label}</T>
      <TextInput
        testID={testID}
        value={value}
        editable={editable}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.muted}
        keyboardType={keyboardType}
        autoCapitalize={autoCapitalize ?? (keyboardType === "email-address" || keyboardType === "url" ? "none" : "sentences")}
        multiline={multiline}
        onFocus={() => setFocus(true)}
        onBlur={() => setFocus(false)}
        style={[s.input, multiline && { minHeight: 96, textAlignVertical: "top", paddingTop: spacing.md }, focus && { borderColor: colors.brand }, !!error && { borderColor: colors.error }, !editable && { opacity: 0.6 }]}
      />
      {error ? <T v="caption" color={colors.error}>{error}</T> : hint ? <T v="caption">{hint}</T> : null}
    </View>
  );
}

function FieldButton({ label, display, onPress, testID, icon, placeholder }: { label: string; display?: string; onPress: () => void; testID?: string; icon: IconName; placeholder: string }) {
  const s = useStyles();
  const { colors } = useTheme();
  return (
    <View style={{ gap: spacing.xs, flex: 1 }}>
      <T v="label">{label}</T>
      <Pressable testID={testID} onPress={onPress} style={[s.input, { flexDirection: "row", alignItems: "center", justifyContent: "space-between" }]}>
        <Text style={[s.body, !display && { color: colors.muted }]} numberOfLines={1}>{display || placeholder}</Text>
        <Icon name={icon} size={18} color={colors.muted} />
      </Pressable>
    </View>
  );
}

/** Date picker: native dialog on Android; typed YYYY-MM-DD on web. Value is "YYYY-MM-DD" or "". */
export function DateField({ label, value, onChange, testID, optional }: { label: string; value: string; onChange: (v: string) => void; testID?: string; optional?: boolean }) {
  const [iosOpen, setIosOpen] = useState(false);
  if (Platform.OS === "web") return <View style={{ flex: 1 }}><Field label={label} value={value} onChangeText={onChange} placeholder="YYYY-MM-DD" testID={testID} /></View>;
  const open = () => {
    const cur = value ? fromISO(value) : new Date();
    if (Platform.OS === "android") DateTimePickerAndroid.open({ value: cur, mode: "date", onChange: (e, d) => e.type === "set" && d && onChange(toISO(d)) });
    else setIosOpen(true);
  };
  return (
    <View style={{ flex: 1, gap: spacing.xs }}>
      <FieldButton label={label} display={value ? fmtDate(value) : ""} onPress={open} testID={testID} icon="calendar-outline" placeholder={optional ? "Optional" : "Select date"} />
      {optional && value ? <Pressable onPress={() => onChange("")}><T v="caption">Clear date</T></Pressable> : null}
      {iosOpen && <DateTimePicker value={value ? fromISO(value) : new Date()} mode="date" onChange={(_, d) => { setIosOpen(false); if (d) onChange(toISO(d)); }} />}
    </View>
  );
}

export function TimeField({ label, value, onChange, testID }: { label: string; value: string; onChange: (v: string) => void; testID?: string }) {
  const [iosOpen, setIosOpen] = useState(false);
  if (Platform.OS === "web") return <View style={{ flex: 1 }}><Field label={label} value={value} onChangeText={onChange} placeholder="HH:MM" testID={testID} /></View>;
  const cur = new Date();
  if (value) cur.setHours(Number(value.split(":")[0]), Number(value.split(":")[1]), 0);
  const set = (d?: Date) => d && onChange(`${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`);
  const open = () => (Platform.OS === "android" ? DateTimePickerAndroid.open({ value: cur, mode: "time", is24Hour: false, onChange: (e, d) => e.type === "set" && set(d) }) : setIosOpen(true));
  return (
    <View style={{ flex: 1 }}>
      <FieldButton label={label} display={value ? fmtTime(value) : ""} onPress={open} testID={testID} icon="time-outline" placeholder="Select time" />
      {iosOpen && <DateTimePicker value={cur} mode="time" onChange={(_, d) => { setIosOpen(false); set(d); }} />}
    </View>
  );
}

export type Option = { label: string; value: string; sub?: string };
/** Select from a list in a bottom sheet; supports search and multi-select. */
export function SelectField({
  label, value, options, onChange, testID, multi, placeholder = "Select", searchable,
}: {
  label: string; value: string | string[]; options: (Option | string)[]; onChange: (v: any) => void; testID?: string; multi?: boolean; placeholder?: string; searchable?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const s = useStyles();
  const { colors } = useTheme();
  const opts: Option[] = options.map((o) => (typeof o === "string" ? { label: o, value: o } : o));
  const sel = Array.isArray(value) ? value : value ? [value] : [];
  const display = opts.filter((o) => sel.includes(o.value)).map((o) => o.label).join(", ") || (Array.isArray(value) ? "" : value);
  const shown = useMemo(() => opts.filter((o) => !q || `${o.label} ${o.sub ?? ""}`.toLowerCase().includes(q.toLowerCase())), [opts, q]);
  return (
    <>
      <FieldButton label={label} display={display} onPress={() => setOpen(true)} testID={testID} icon="chevron-down" placeholder={placeholder} />
      <Sheet visible={open} onClose={() => setOpen(false)} title={label}>
        {searchable && <Field label="Search" value={q} onChangeText={setQ} placeholder="Type to filter" testID={`${testID}-search`} />}
        <ScrollView style={{ maxHeight: 420 }} keyboardShouldPersistTaps="handled">
          {shown.length === 0 && <T v="caption" style={{ padding: spacing.md }}>No options. Add them in Settings.</T>}
          {shown.map((o) => {
            const on = sel.includes(o.value);
            return (
              <Pressable
                key={o.value}
                testID={`${testID}-option-${o.value}`}
                onPress={() => {
                  if (multi) onChange(on ? sel.filter((x) => x !== o.value) : [...sel, o.value]);
                  else { onChange(o.value); setOpen(false); }
                }}
                style={({ pressed }) => [s.optRow, pressed && { backgroundColor: colors.surfaceTertiary }]}
              >
                <View style={{ flex: 1 }}>
                  <T>{o.label}</T>
                  {o.sub ? <T v="caption">{o.sub}</T> : null}
                </View>
                {on && <Icon name={multi ? "checkbox" : "checkmark-circle"} color={colors.brand} />}
                {!on && multi && <Icon name="square-outline" color={colors.muted} />}
              </Pressable>
            );
          })}
        </ScrollView>
        {multi && <Button title="Done" onPress={() => setOpen(false)} testID={`${testID}-done`} />}
      </Sheet>
    </>
  );
}

export function Sheet({ visible, onClose, title, children }: { visible: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
  const s = useStyles();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
        <Pressable style={s.backdrop} onPress={onClose} />
        <View style={[s.sheet, { paddingBottom: insets.bottom + spacing.lg, maxHeight: "88%" }]}>
          <View style={s.grabber} />
          <View style={{ flexDirection: "row", alignItems: "center", marginBottom: spacing.sm }}>
            <T v="h3" style={{ flex: 1 }}>{title}</T>
            <IconButton name="close" onPress={onClose} testID="sheet-close-button" />
          </View>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: spacing.md }} showsVerticalScrollIndicator={false}>
            {children}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export function Card({ children, style, onPress, testID, index = 0 }: { children: React.ReactNode; style?: StyleProp<ViewStyle>; onPress?: () => void; testID?: string; index?: number }) {
  const s = useStyles();
  const inner = onPress ? (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [s.card, style, pressed && { opacity: 0.85, transform: [{ scale: 0.99 }] }]}>
      {children}
    </Pressable>
  ) : (
    <View testID={testID} style={[s.card, style]}>{children}</View>
  );
  const flex = StyleSheet.flatten(style)?.flex;
  return <Animated.View style={flex ? { flex } : undefined} entering={FadeInDown.delay(Math.min(index, 8) * 40).duration(260)}>{inner}</Animated.View>;
}

export function Row({ label, value, strong, testID, color }: { label: string; value: React.ReactNode; strong?: boolean; testID?: string; color?: string }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.md, paddingVertical: 3 }}>
      <T v="caption" style={{ flexShrink: 1 }}>{label}</T>
      <T testID={testID} v={strong ? "h3" : "body"} color={color} style={{ flexShrink: 1, textAlign: "right" }}>{value}</T>
    </View>
  );
}

export function useTone() {
  const { colors } = useTheme();
  return (status?: string) => {
    const k = (status ?? "").toLowerCase();
    if (/(fully paid|confirmed|accepted|complete|delivered|final|available|done|active)/.test(k)) return [colors.successSoft, colors.success];
    if (/(cancel|reject|lost|expired|conflict|unpaid|overdue|full|busy|inactive)/.test(k)) return [colors.errorSoft, colors.error];
    if (/(partial|sent|tentative|pending|warning|booked)/.test(k)) return [colors.warningSoft, colors.warning];
    return [colors.surfaceTertiary, colors.onSurfaceTertiary];
  };
}

export function Badge({ text, testID, tone }: { text: string; testID?: string; tone?: [string, string] }) {
  const toneFor = useTone();
  const [bg, fg] = tone ?? toneFor(text);
  return (
    <View testID={testID} style={{ backgroundColor: bg, paddingHorizontal: spacing.sm, paddingVertical: 3, borderRadius: radius.pill, alignSelf: "flex-start" }}>
      <Text style={{ color: fg, fontFamily: fonts.semibold, fontSize: 11 }}>{text}</Text>
    </View>
  );
}

export function Chips({ options, value, onChange, testID }: { options: string[]; value: string; onChange: (v: string) => void; testID: string }) {
  const s = useStyles();
  const { colors } = useTheme();
  return (
    <View style={{ height: 56, justifyContent: "center" }}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.sm, paddingHorizontal: spacing.lg, alignItems: "center" }}>
        {options.map((o) => {
          const on = o === value;
          return (
            <Pressable key={o} testID={`${testID}-${o}`} onPress={() => onChange(o)} style={[s.chip, on && { backgroundColor: colors.brandPrimary, borderColor: colors.brandPrimary }]}>
              <Text style={[s.chipText, on && { color: colors.onBrandPrimary }]}>{o}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
    </View>
  );
}

export function Segmented({ options, value, onChange, testID }: { options: string[]; value: string; onChange: (v: string) => void; testID: string }) {
  const s = useStyles();
  const { colors } = useTheme();
  return (
    <View style={s.seg}>
      {options.map((o) => (
        <Pressable key={o} testID={`${testID}-${o.toLowerCase()}`} onPress={() => onChange(o)} style={[s.segItem, o === value && { backgroundColor: colors.surfaceSecondary, elevation: 1 }]}>
          <Text style={[s.chipText, o === value && { color: colors.onSurface, fontFamily: fonts.bold }]} numberOfLines={1}>{o}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export function Section({ title, action, children, testID }: { title: string; action?: React.ReactNode; children?: React.ReactNode; testID?: string }) {
  return (
    <View style={{ gap: spacing.sm, marginTop: spacing.sm }} testID={testID}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 32 }}>
        <T v="label" style={{ textTransform: "uppercase", letterSpacing: 0.8 }}>{title}</T>
        {action}
      </View>
      {children}
    </View>
  );
}

export function Empty({ icon = "aperture-outline", title, subtitle, action, testID }: { icon?: IconName; title: string; subtitle?: string; action?: React.ReactNode; testID?: string }) {
  const { colors } = useTheme();
  return (
    <View testID={testID} style={{ alignItems: "center", padding: spacing.xl, gap: spacing.sm }}>
      <View style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: colors.accentSoft, alignItems: "center", justifyContent: "center" }}>
        <Icon name={icon} size={26} color={colors.onAccentSoft} />
      </View>
      <T v="h3" style={{ textAlign: "center" }}>{title}</T>
      {subtitle ? <T v="caption" style={{ textAlign: "center" }}>{subtitle}</T> : null}
      {action}
    </View>
  );
}

export function Loading() {
  const { colors } = useTheme();
  return <View style={{ padding: spacing.xxl, alignItems: "center" }}><ActivityIndicator color={colors.brand} /></View>;
}

export function ErrorView({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <Empty icon="cloud-offline-outline" title="Couldn't load" subtitle={message} testID="error-view" action={<Button small title="Retry" onPress={onRetry} testID="error-retry-button" />} />;
}

export function Fab({ onPress, testID, icon = "add", bottom }: { onPress: () => void; testID: string; icon?: IconName; bottom: number }) {
  const { colors } = useTheme();
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => ({ position: "absolute", right: spacing.lg, bottom, width: 56, height: 56, borderRadius: 18, backgroundColor: colors.accent, alignItems: "center", justifyContent: "center", elevation: 4, shadowColor: colors.brand, shadowOpacity: 0.2, shadowRadius: 8, shadowOffset: { width: 0, height: 4 }, transform: [{ scale: pressed ? 0.94 : 1 }] })}>
      <Icon name={icon} size={26} color={colors.onAccent} />
    </Pressable>
  );
}

export function Progress({ value, total }: { value: number; total: number }) {
  const { colors } = useTheme();
  const pct = total ? Math.min(value / total, 1) : 0;
  return (
    <View style={{ height: 6, backgroundColor: colors.surfaceTertiary, borderRadius: 3, overflow: "hidden" }}>
      <View style={{ width: `${pct * 100}%`, height: 6, backgroundColor: pct >= 1 ? colors.success : colors.accent }} />
    </View>
  );
}

export const useStyles = makeStyles((c) => ({
  screen: { flex: 1, backgroundColor: c.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.lg, paddingBottom: spacing.md, backgroundColor: c.surface, borderBottomWidth: 1, borderBottomColor: c.border },
  footer: { paddingHorizontal: spacing.lg, paddingTop: spacing.md, backgroundColor: c.surfaceSecondary, borderTopWidth: 1, borderTopColor: c.border, flexDirection: "row", gap: spacing.sm },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center", borderRadius: 22 },
  h1: { fontFamily: fonts.heavy, fontSize: 26, color: c.onSurface, letterSpacing: -0.5 },
  h2: { fontFamily: fonts.bold, fontSize: 20, color: c.onSurface, letterSpacing: -0.3 },
  h3: { fontFamily: fonts.bold, fontSize: 16, color: c.onSurface },
  body: { fontFamily: fonts.regular, fontSize: 14, color: c.onSurfaceSecondary, lineHeight: 20 },
  label: { fontFamily: fonts.semibold, fontSize: 12, color: c.onSurfaceTertiary },
  caption: { fontFamily: fonts.regular, fontSize: 12, color: c.muted, lineHeight: 17 },
  mono: { fontFamily: fonts.bold, fontSize: 22, color: c.onSurface, letterSpacing: -0.5 },
  input: { minHeight: 48, borderWidth: 1, borderColor: c.border, borderRadius: radius.md, paddingHorizontal: spacing.md, backgroundColor: c.surfaceSecondary, fontFamily: fonts.regular, fontSize: 15, color: c.onSurface },
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.md, padding: spacing.lg, borderWidth: 1, borderColor: c.border, gap: spacing.xs },
  chip: { height: 36, flexShrink: 0, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: c.borderStrong, backgroundColor: c.surfaceSecondary, justifyContent: "center" },
  chipText: { fontFamily: fonts.semibold, fontSize: 13, color: c.onSurfaceTertiary },
  seg: { flexDirection: "row", backgroundColor: c.surfaceTertiary, borderRadius: radius.md, padding: 3 },
  segItem: { flex: 1, height: 38, alignItems: "center", justifyContent: "center", borderRadius: 10, paddingHorizontal: 4 },
  backdrop: { flex: 1, backgroundColor: c.overlay },
  sheet: { backgroundColor: c.surface, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, paddingHorizontal: spacing.lg, paddingTop: spacing.sm },
  grabber: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: c.borderStrong, marginBottom: spacing.sm },
  optRow: { flexDirection: "row", alignItems: "center", minHeight: 52, paddingHorizontal: spacing.sm, borderBottomWidth: 1, borderBottomColor: c.divider, gap: spacing.sm },
}));
