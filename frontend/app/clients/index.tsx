import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { fmtDate, useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Card, Chips, Empty, ErrorView, Fab, Icon, Loading, Screen, T, useStyles } from "@/src/ui";

export default function Clients() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const ui = useStyles();
  const { colors } = useTheme();
  const { data: settings } = useSettings();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All");
  const archived = status === "Archived";
  const qs = new URLSearchParams({ q: search, ...(status !== "All" && !archived ? { status } : {}), ...(archived ? { archived: "true" } : {}) });
  const q = useQuery<any[]>({ queryKey: ["clients", qs.toString()], queryFn: () => api(`/clients?${qs}`) });
  return (
    <Screen title="Clients" scroll={false} testID="clients-screen" padBottom={false}>
      <View style={{ paddingHorizontal: spacing.lg, paddingTop: spacing.md }}>
        <View style={[ui.input, { flexDirection: "row", alignItems: "center", gap: spacing.sm }]}>
          <Icon name="search" size={18} color={colors.muted} />
          <TextInput testID="clients-search-input" value={search} onChangeText={setSearch} placeholder="Search name, phone, venue" placeholderTextColor={colors.muted} style={[ui.body, { flex: 1, height: 46 }]} />
        </View>
      </View>
      <Chips options={["All", ...(settings?.lead_statuses ?? []), "Archived"]} value={status} onChange={setStatus} testID="clients-status-filter" />
      <FlatList
        data={q.data ?? []}
        keyExtractor={(c) => c.id}
        contentContainerStyle={{ padding: spacing.lg, paddingTop: 0, gap: spacing.md, paddingBottom: insets.bottom + 96 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} />}
        renderItem={({ item: c, index }) => (
          <Card index={index} testID={`client-row-${c.id}`} onPress={() => router.push(`/clients/${c.id}`)}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
              <View style={{ flex: 1 }}>
                <T v="h3">{c.name}</T>
                <T v="caption">{c.phone}{c.event_type ? ` · ${c.event_type}` : ""}{c.event_date ? ` · ${fmtDate(c.event_date)}` : ""}</T>
              </View>
              {c.status ? <Badge text={c.status} /> : null}
            </View>
          </Card>
        )}
        ListEmptyComponent={q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : <Empty title="No clients yet" subtitle="Register an inquiry, or create a quotation and the client is saved automatically." />}
      />
      <Fab testID="clients-add-fab" bottom={insets.bottom + spacing.lg} onPress={() => router.push("/clients/edit")} />
    </Screen>
  );
}
