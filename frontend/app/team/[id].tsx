import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Linking, View } from "react-native";

import { api } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { fmtDate, fmtTime, useMoney } from "@/src/hooks";
import { spacing } from "@/src/theme";
import { Badge, Button, Card, ErrorView, IconButton, Loading, Row, Screen, Section, T } from "@/src/ui";

export default function MemberDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const owner = useIsOwner();
  const money = useMoney();
  const q = useQuery<any>({ queryKey: ["member", id], queryFn: () => api(`/team/${id}`) });
  if (q.isLoading) return <Screen title="Member"><Loading /></Screen>;
  if (q.isError) return <Screen title="Member"><ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /></Screen>;
  const { member: m, assignments, payments, totals } = q.data;
  return (
    <Screen title={m.name} subtitle={m.roles.join(", ")} testID="member-detail-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}
      right={owner ? <IconButton name="create-outline" testID="member-edit-button" onPress={() => router.push(`/team/edit?id=${id}`)} /> : undefined}>
      <Card>
        <View style={{ flexDirection: "row", justifyContent: "space-between" }}><T v="h3">{m.phone}</T><Badge text={m.active ? "Active" : "Inactive"} /></View>
        {owner && Object.entries(m.default_rates ?? {}).map(([r, x]) => <Row key={r} label={`Default · ${r}`} value={money(x as number)} />)}
        {m.notes ? <T v="caption">{m.notes}</T> : null}
        <Button small variant="secondary" icon="call-outline" title="Call" onPress={() => Linking.openURL(`tel:${m.phone}`).catch(() => null)} testID="member-call-button" />
      </Card>
      {owner && totals && (
        <Card>
          <Row label="Total payable" value={money(totals.payable)} testID="member-total-payable" />
          <Row label="Paid" value={money(totals.paid)} testID="member-total-paid" />
          <Row label="Pending" value={money(totals.pending)} strong testID="member-total-pending" />
        </Card>
      )}
      <Section title={`Assignments (${assignments.length})`}>
        {assignments.length === 0 && <T v="caption">No assignments yet.</T>}
        {assignments.map((a: any, i: number) => (
          <Card key={a.id} index={i} onPress={() => router.push(`/bookings/${a.booking_id}`)} testID={`member-assignment-${a.id}`}>
            <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
              <View style={{ flex: 1 }}><T v="h3">{a.client_name}</T><T v="caption">{a.role} · {a.event_type} · {fmtDate(a.event_date)} {a.reporting_time ? `· ${fmtTime(a.reporting_time)}` : ""}</T></View>
              <Badge text={a.booking_status ?? ""} />
            </View>
            {owner && <Row label="Rate · paid · pending" value={`${money(a.rate)} · ${money(a.paid)} · ${money(a.pending)}`} />}
          </Card>
        ))}
      </Section>
      {owner && payments?.length > 0 && (
        <Section title="Payments">
          {payments.map((p: any) => <Card key={p.id}><Row label={`${fmtDate(p.date)} · ${p.mode}${p.voided ? " (voided)" : ""}`} value={money(p.amount)} /></Card>)}
        </Section>
      )}
      <View style={{ height: spacing.sm }} />
    </Screen>
  );
}
