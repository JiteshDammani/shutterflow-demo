import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Linking, View } from "react-native";

import { api, mutate } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { BookingCard, QuoteCard } from "@/src/components/cards";
import { EventSummaryCard } from "@/src/components/event-editor";
import { useFeedback } from "@/src/feedback";
import { fmtDate, fmtDateTime, useMoney } from "@/src/hooks";
import { spacing } from "@/src/theme";
import { Badge, Button, Card, ErrorView, IconButton, Loading, Row, Screen, Section, T } from "@/src/ui";

export default function ClientDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const owner = useIsOwner();
  const money = useMoney();
  const { confirm, toast } = useFeedback();
  const q = useQuery<any>({ queryKey: ["client", id], queryFn: () => api(`/clients/${id}`) });
  if (q.isLoading) return <Screen title="Client"><Loading /></Screen>;
  if (q.isError) return <Screen title="Client"><ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /></Screen>;
  const { client: c, events = [], bookings, quotations, payments, deliverables, activities, totals } = q.data;
  return (
    <Screen title={c.name} subtitle={c.phone} testID="client-detail-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}
      right={<IconButton name="create-outline" testID="client-edit-button" onPress={() => router.push(`/clients/edit?id=${id}`)} />}>
      <Card>
        <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
          <T v="h3">Details</T>
          <View style={{ flexDirection: "row", gap: spacing.xs }}>{c.archived && <Badge text="Archived" />}{c.status ? <Badge text={c.status} testID="client-status-badge" /> : null}</View>
        </View>
        <Row label="WhatsApp" value={c.phone} />
        {c.alt_phone ? <Row label="Alternate" value={c.alt_phone} /> : null}
        {c.email ? <Row label="Email" value={c.email} /> : null}
        {c.requirements ? <T v="caption">Requirements: {c.requirements}</T> : null}
        {c.notes ? <T v="caption">Notes: {c.notes}</T> : null}
        <View style={{ flexDirection: "row", gap: spacing.sm, marginTop: spacing.sm }}>
          <Button small style={{ flex: 1 }} variant="secondary" icon="call-outline" title="Call" testID="client-call-button" onPress={() => Linking.openURL(`tel:${c.phone}`).catch(() => toast("Can't place calls on this device", "error"))} />
          {owner && <Button small style={{ flex: 1 }} icon="document-text-outline" title="New quote" testID="client-new-quote-button" onPress={() => router.push(`/quotes/edit?client_id=${id}`)} />}
        </View>
      </Card>
      <Section title={`Events (${events.length})`} testID="client-events-section">
        {events.length ? events.map((e: any, i: number) => <EventSummaryCard key={e.id} e={e} index={i} />) : <T v="caption">No events yet. Tap the pencil to add them.</T>}
      </Section>
      {owner && totals && (
        <Card>
          <Row label="Total contracted" value={money(totals.contracted)} testID="client-total-contracted" />
          <Row label="Received" value={money(totals.received)} testID="client-total-received" />
          <Row label="Balance" value={money(totals.balance)} strong testID="client-total-balance" />
        </Card>
      )}
      {owner && (
        <Section title={`Quotations (${quotations.length})`}>
          {quotations.length ? quotations.map((x: any, i: number) => <QuoteCard key={x.id} q={x} index={i} />) : <T v="caption">None yet.</T>}
        </Section>
      )}
      <Section title={`Bookings (${bookings.length})`}>
        {bookings.length ? bookings.map((b: any, i: number) => <BookingCard key={b.id} b={b} index={i} />) : <T v="caption">None yet.</T>}
      </Section>
      {owner && payments?.length > 0 && (
        <Section title="Payments">
          {payments.map((p: any) => (
            <Card key={p.id}><Row label={`${fmtDate(p.date)} · ${p.mode}${p.voided ? " (voided)" : ""}`} value={money(p.amount)} /></Card>
          ))}
        </Section>
      )}
      {deliverables.length > 0 && (
        <Section title="Deliverables & links">
          {deliverables.map((d: any) => (
            <Card key={d.id}>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}><T v="h3">{d.type}</T><Badge text={d.stage} /></View>
              {d.links.map((l: any) => <T key={l.id} v="caption" numberOfLines={1}>{l.label}: {l.url}</T>)}
            </Card>
          ))}
        </Section>
      )}
      <Section title="Activity">
        {activities.length ? activities.slice(0, 30).map((a: any) => (
          <View key={a.id} style={{ paddingVertical: 4 }}>
            <T>{a.action}{a.details ? ` — ${a.details}` : ""}</T>
            <T v="caption">{fmtDateTime(a.at)} · {a.by}</T>
          </View>
        )) : <T v="caption">No activity yet.</T>}
      </Section>
      {owner && (
        <Button variant={c.archived ? "secondary" : "danger"} title={c.archived ? "Restore client" : "Archive client"} testID="client-archive-button" onPress={async () => {
          if (!c.archived && !(await confirm({ title: "Archive client?", message: "The client is hidden from lists. Bookings, quotations and payments are kept.", confirmText: "Archive", danger: true }))) return;
          try { await mutate(`/clients/${id}/archive`, "POST", { archived: !c.archived }); toast(c.archived ? "Restored" : "Archived"); } catch (e: any) { toast(e.message, "error"); }
        }} />
      )}
    </Screen>
  );
}
