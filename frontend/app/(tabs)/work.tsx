import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { BookingCard, QuoteCard } from "@/src/components/cards";
import { useFeedback } from "@/src/feedback";
import { todayISO, useSettings } from "@/src/hooks";
import { usesNativeTabs } from "@/src/navigation";
import { makeStyles, spacing, useTheme } from "@/src/theme";
import { Chips, Empty, ErrorView, Fab, Icon, Loading, Segmented, T, useStyles as useUi } from "@/src/ui";

export default function Work() {
  const insets = useSafeAreaInsets();
  const owner = useIsOwner();
  const router = useRouter();
  const s = useStyles();
  const ui = useUi();
  const { colors } = useTheme();
  const { confirm } = useFeedback();
  const { data: settings } = useSettings();
  const [tab, setTab] = useState("Upcoming");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All");
  const isQuotes = tab === "Quotes";

  const path = isQuotes
    ? `/quotations?${new URLSearchParams({ q: search, ...(status !== "All" ? { status } : {}) })}`
    : `/bookings?${new URLSearchParams({ q: search, ...(tab === "Upcoming" ? { start: todayISO() } : {}), ...(status !== "All" ? { status } : {}) })}`;
  const q = useQuery<any[]>({ queryKey: ["work", path], queryFn: () => api(path) });
  const data = tab === "All" ? [...(q.data ?? [])].reverse() : q.data ?? [];
  const statuses = ["All", ...((isQuotes ? settings?.quote_statuses : settings?.booking_statuses) ?? [])];
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;

  return (
    <View style={s.root} testID="work-screen">
      <View style={[s.header, { paddingTop: insets.top + spacing.sm }]}>
        <T v="h2" style={{ paddingHorizontal: spacing.lg }}>Work</T>
        <View style={{ paddingHorizontal: spacing.lg, gap: spacing.sm }}>
          <Segmented options={owner ? ["Upcoming", "All", "Quotes"] : ["Upcoming", "All"]} value={tab} onChange={(v) => { setTab(v); setStatus("All"); }} testID="work-tab" />
          <View style={[ui.input, { flexDirection: "row", alignItems: "center", gap: spacing.sm }]}>
            <Icon name="search" size={18} color={colors.muted} />
            <TextInput testID="work-search-input" value={search} onChangeText={setSearch} placeholder="Search client, venue, number" placeholderTextColor={colors.muted} style={[ui.body, { flex: 1, height: 46 }]} />
          </View>
        </View>
        <Chips options={statuses} value={status} onChange={setStatus} testID="work-status-filter" />
      </View>
      <FlatList
        data={q.isLoading ? [] : data}
        keyExtractor={(i) => i.id}
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: bottomChrome + 96 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} colors={[colors.brand]} />}
        renderItem={({ item, index }) => (isQuotes ? <QuoteCard q={item} index={index} /> : <BookingCard b={item} index={index} />)}
        ListEmptyComponent={q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : (
          <Empty title={isQuotes ? "No quotations" : "No bookings"} subtitle={isQuotes ? "Create a quotation and share it as PDF or WhatsApp." : "Convert an accepted quotation or add a booking."} testID="work-empty" />
        )}
      />
      {owner && (
        <Fab testID="work-add-fab" bottom={bottomChrome + spacing.lg} onPress={async () => {
          if (isQuotes) return router.push("/quotes/edit");
          const quote = await confirm({ title: "Create new", message: "Start with a quotation (recommended) or add a booking directly?", confirmText: "Quotation", cancelText: "Direct booking" });
          router.push(quote ? "/quotes/edit" : "/bookings/edit");
        }} />
      )}
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { backgroundColor: c.surface, borderBottomWidth: 1, borderBottomColor: c.border, gap: spacing.sm },
}));
