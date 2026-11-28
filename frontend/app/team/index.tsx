import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { useSettings } from "@/src/hooks";
import { spacing } from "@/src/theme";
import { Badge, Card, Chips, DateField, Empty, ErrorView, Fab, Loading, Screen, T, TimeField } from "@/src/ui";

export default function Team() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const owner = useIsOwner();
  const { data: s } = useSettings();
  const [role, setRole] = useState("All roles");
  const [date, setDate] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const q = useQuery<any[]>({ queryKey: ["team"], queryFn: () => api("/team") });
  const av = useQuery<any[]>({
    queryKey: ["team-availability", date, start, end], enabled: !!date,
    queryFn: () => api(`/team-availability?${new URLSearchParams({ event_date: date, ...(start && end ? { start, end } : {}) })}`),
  });
  const busy: Record<string, any> = Object.fromEntries((av.data ?? []).map((r) => [r.member.id, r]));
  const list = (q.data ?? []).filter((m) => role === "All roles" || m.roles.includes(role));
  return (
    <Screen title="Team" scroll={false} testID="team-screen" padBottom={false}>
      <Chips options={["All roles", ...(s?.team_roles ?? [])]} value={role} onChange={setRole} testID="team-role-filter" />
      <View style={{ paddingHorizontal: spacing.lg, gap: spacing.sm }}>
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          <DateField label="Check availability on" value={date} onChange={setDate} testID="team-availability-date" optional />
        </View>
        {date ? (
          <View style={{ flexDirection: "row", gap: spacing.sm }}>
            <TimeField label="From" value={start} onChange={setStart} testID="team-availability-start" />
            <TimeField label="To" value={end} onChange={setEnd} testID="team-availability-end" />
          </View>
        ) : null}
      </View>
      <FlatList
        data={list}
        keyExtractor={(m) => m.id}
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + 96 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} />}
        renderItem={({ item: m, index }) => {
          const a = busy[m.id];
          return (
            <Card index={index} testID={`team-row-${m.id}`} onPress={() => router.push(`/team/${m.id}`)}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
                <View style={{ flex: 1 }}>
                  <T v="h3">{m.name}</T>
                  <T v="caption">{m.roles.join(", ")}</T>
                </View>
                <View style={{ alignItems: "flex-end", gap: 4 }}>
                  {!m.active && <Badge text="Inactive" />}
                  {date && m.active && a && <Badge text={a.status === "busy" ? "Busy" : "Available"} testID={`team-row-${m.id}-availability`} />}
                </View>
              </View>
              {a?.bookings?.map((b: any, i: number) => <T key={i} v="caption">Busy: {b.client_name} {b.start_time}–{b.end_time}</T>)}
            </Card>
          );
        }}
        ListEmptyComponent={q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : <Empty icon="people-outline" title="No team members" subtitle="Add photographers, cinematographers, editors and more." />}
      />
      {owner && <Fab testID="team-add-fab" bottom={insets.bottom + spacing.lg} onPress={() => router.push("/team/edit")} />}
    </Screen>
  );
}
