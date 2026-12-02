import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { BookingCard } from "@/src/components/cards";
import { DAYS, fmtDate, fromISO, MONTHS, todayISO, toISO, useSettings } from "@/src/hooks";
import { usesNativeTabs } from "@/src/navigation";
import { fonts, makeStyles, radius, spacing, useTheme } from "@/src/theme";
import { Chips, ErrorView, IconButton, Loading, Segmented, T } from "@/src/ui";

const addDays = (iso: string, n: number) => { const d = fromISO(iso); d.setDate(d.getDate() + n); return toISO(d); };

export default function Calendar() {
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const { colors } = useTheme();
  const { data: settings } = useSettings();
  const [mode, setMode] = useState("Month");
  const [selected, setSelected] = useState(todayISO());
  const [typeF, setTypeF] = useState("All types");
  const [statusF, setStatusF] = useState("All statuses");

  const range = useMemo(() => {
    const d = fromISO(selected);
    if (mode === "Month") {
      const first = new Date(d.getFullYear(), d.getMonth(), 1);
      const start = new Date(first); start.setDate(1 - first.getDay());
      const end = new Date(start); end.setDate(start.getDate() + 41);
      return { start: toISO(start), end: toISO(end), first };
    }
    if (mode === "Week") { const start = addDays(selected, -d.getDay()); return { start, end: addDays(start, 6), first: d }; }
    return { start: selected, end: selected, first: d };
  }, [mode, selected]);

  const qs = new URLSearchParams({ start: range.start, end: range.end, ...(typeF !== "All types" ? { event_type: typeF } : {}), ...(statusF !== "All statuses" ? { status: statusF } : {}) });
  const q = useQuery<any[]>({ queryKey: ["bookings", qs.toString()], queryFn: () => api(`/bookings?${qs}`) });
  const byDate = useMemo(() => {
    const m: Record<string, any[]> = {};
    // a booking appears on every day it has an event (once per day, however many events that day)
    (q.data ?? []).forEach((b) => {
      const days = new Set<string>((b.events ?? []).map((e: any) => e.event_date));
      if (!days.size) days.add(b.event_date);
      days.forEach((d) => { if (d >= range.start && d <= range.end) (m[d] ||= []).push(b); });
    });
    return m;
  }, [q.data, range]);
  const counted = settings?.capacity_statuses ?? [];
  const limit = settings?.daily_capacity ?? 3;
  const countFor = (iso: string) => (byDate[iso] ?? []).filter((b) => !b.is_inactive).length;
  const capFor = (iso: string) => (byDate[iso] ?? []).filter((b) => counted.includes(b.status)).length;

  const shift = (n: number) => {
    if (mode === "Month") { const d = fromISO(selected); setSelected(toISO(new Date(d.getFullYear(), d.getMonth() + n, 1))); }
    else setSelected(addDays(selected, n * (mode === "Week" ? 7 : 1)));
  };
  const title = mode === "Month" ? `${MONTHS[range.first.getMonth()]} ${range.first.getFullYear()}` : mode === "Week" ? `${fmtDate(range.start)} – ${fmtDate(range.end)}` : fmtDate(selected, true);
  const today = todayISO();
  const days = mode === "Month" ? Array.from({ length: 42 }, (_, i) => addDays(range.start, i)) : [];
  const weekDays = mode === "Week" ? Array.from({ length: 7 }, (_, i) => addDays(range.start, i)) : [];
  const list = byDate[selected] ?? [];

  return (
    <View style={s.root} testID="calendar-screen">
      <View style={[s.header, { paddingTop: insets.top + spacing.sm }]}>
        <View style={{ flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.lg }}>
          <T v="h2" style={{ flex: 1 }} testID="calendar-title">{title}</T>
          <IconButton name="chevron-back" onPress={() => shift(-1)} testID="calendar-prev" />
          <Pressable onPress={() => setSelected(todayISO())} testID="calendar-today" style={{ paddingHorizontal: spacing.sm, height: 44, justifyContent: "center" }}><T v="label">Today</T></Pressable>
          <IconButton name="chevron-forward" onPress={() => shift(1)} testID="calendar-next" />
        </View>
        <View style={{ paddingHorizontal: spacing.lg }}>
          <Segmented options={["Month", "Week", "Day"]} value={mode} onChange={setMode} testID="calendar-mode" />
        </View>
        <Chips options={["All types", ...(settings?.event_types ?? [])]} value={typeF} onChange={setTypeF} testID="calendar-filter-type" />
        <View style={{ marginTop: -spacing.md }}>
          <Chips options={["All statuses", ...(settings?.booking_statuses ?? [])]} value={statusF} onChange={setStatusF} testID="calendar-filter-status" />
        </View>
      </View>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} colors={[colors.brand]} />}>
        {q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : null}
        {mode === "Month" && (
          <View>
            <View style={{ flexDirection: "row" }}>{DAYS.map((d) => <T key={d} v="caption" style={{ flex: 1, textAlign: "center" }}>{d[0]}</T>)}</View>
            <View style={{ flexDirection: "row", flexWrap: "wrap", marginTop: spacing.xs }}>
              {days.map((iso) => {
                const n = countFor(iso);
                const cap = capFor(iso);
                const full = cap >= limit;
                const inMonth = fromISO(iso).getMonth() === range.first.getMonth();
                const sel = iso === selected;
                const first = (byDate[iso] ?? []).find((b) => !b.is_inactive);
                return (
                  <Pressable key={iso} testID={`calendar-day-${iso}`} onPress={() => setSelected(iso)} style={{ width: `${100 / 7}%`, padding: 2 }}>
                    <View style={[s.cell, !inMonth && { opacity: 0.35 }, n > 0 && { backgroundColor: colors.accentSoft }, full && { backgroundColor: colors.brandPrimary }, sel && { borderColor: colors.accent, borderWidth: 2 }]}>
                      <Text style={[s.dayNum, iso === today && { textDecorationLine: "underline" }, full && { color: colors.onBrandPrimary }]}>{fromISO(iso).getDate()}</Text>
                      {n > 0 && (
                        <View style={[s.count, full && { backgroundColor: colors.accent }]}>
                          <Text testID={`calendar-count-${iso}`} style={[s.countText, full && { color: colors.onAccent }]}>{n}</Text>
                        </View>
                      )}
                      {first && <Text numberOfLines={1} style={[s.cellLabel, full && { color: colors.onBrandPrimary }]}>{first.client_name.split(" ")[0]}</Text>}
                    </View>
                  </Pressable>
                );
              })}
            </View>
            <View style={{ flexDirection: "row", gap: spacing.md, marginTop: spacing.sm, flexWrap: "wrap" }}>
              <Legend color={colors.accentSoft} label="Has bookings (number = count)" />
              <Legend color={colors.brandPrimary} label={`Full (${limit}/day)`} />
            </View>
          </View>
        )}
        {mode === "Week" && weekDays.map((iso) => (
          <View key={iso} style={{ gap: spacing.sm }}>
            <Pressable onPress={() => { setSelected(iso); setMode("Day"); }} testID={`week-day-${iso}`} style={s.weekHead}>
              <T v="h3" style={{ flex: 1 }}>{fmtDate(iso, true)}</T>
              <DayBadge n={countFor(iso)} full={capFor(iso) >= limit} />
            </Pressable>
            {(byDate[iso] ?? []).map((b, i) => <BookingCard key={b.id} b={b} index={i} showDate={false} day={iso} />)}
          </View>
        ))}
        {mode !== "Week" && (
          <View style={{ gap: spacing.sm }}>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <T v="h3" style={{ flex: 1 }} testID="calendar-selected-date">{fmtDate(selected, true)}</T>
              <T v="caption" testID="calendar-selected-capacity">{capFor(selected)}/{limit} slots used</T>
            </View>
            {q.isLoading ? <Loading /> : list.length ? list.map((b, i) => <BookingCard key={b.id} b={b} index={i} showDate={false} day={selected} />) : <T v="caption">No bookings on this date.</T>}
          </View>
        )}
      </ScrollView>
    </View>
  );
}

function DayBadge({ n, full }: { n: number; full: boolean }) {
  const { colors } = useTheme();
  return (
    <View style={{ minWidth: 28, height: 28, borderRadius: 14, alignItems: "center", justifyContent: "center", paddingHorizontal: 8, backgroundColor: full ? colors.brandPrimary : n ? colors.accentSoft : colors.surfaceTertiary }}>
      <Text style={{ fontFamily: fonts.bold, color: full ? colors.onBrandPrimary : colors.onSurface }}>{n}</Text>
    </View>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
      <View style={{ width: 12, height: 12, borderRadius: 3, backgroundColor: color }} />
      <T v="caption">{label}</T>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { backgroundColor: c.surface, borderBottomWidth: 1, borderBottomColor: c.border, gap: spacing.sm },
  cell: { height: 58, borderRadius: radius.sm, padding: 4, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border, alignItems: "center" },
  dayNum: { fontFamily: fonts.semibold, fontSize: 13, color: c.onSurface },
  count: { minWidth: 18, height: 18, borderRadius: 9, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center", paddingHorizontal: 4, marginTop: 2 },
  countText: { fontFamily: fonts.bold, fontSize: 11, color: c.onBrandPrimary },
  cellLabel: { fontFamily: fonts.regular, fontSize: 9, color: c.onSurfaceTertiary, marginTop: 1 },
  weekHead: { flexDirection: "row", alignItems: "center", minHeight: 44, borderBottomWidth: 1, borderBottomColor: c.divider },
}));
