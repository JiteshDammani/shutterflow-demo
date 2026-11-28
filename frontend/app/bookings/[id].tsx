import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { api, mutate } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { DeliveryTab } from "@/src/booking/delivery";
import { MoneyTab } from "@/src/booking/money";
import { PrepTab } from "@/src/booking/prep";
import { TeamTab } from "@/src/booking/team";
import { useFeedback } from "@/src/feedback";
import { fmtDate, fmtDateTime, fmtTime, useSettings, withCapacity } from "@/src/hooks";
import { spacing } from "@/src/theme";
import { Badge, Button, Card, ErrorView, IconButton, Loading, Row, Screen, Section, Segmented, SelectField, T } from "@/src/ui";

export default function BookingDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const owner = useIsOwner();
  const { data: s } = useSettings();
  const { toast, confirm, message } = useFeedback();
  const [tab, setTab] = useState("Overview");
  const q = useQuery<any>({ queryKey: ["booking", id], queryFn: () => api(`/bookings/${id}`) });
  if (q.isLoading || !s) return <Screen title="Booking"><Loading /></Screen>;
  if (q.isError) return <Screen title="Booking"><ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /></Screen>;
  const data = q.data;
  const b = data.booking;
  const tabs = owner ? ["Overview", "Team", "Money", "Prep", "Delivery"] : ["Overview", "Team", "Prep", "Delivery"];

  const changeStatus = async (status: string) => {
    if (s.inactive_booking_statuses.includes(status) && !(await confirm({ title: `Mark as ${status}?`, message: "Team members are released for this time slot and the date frees up capacity. Payments and history are kept.", confirmText: status, danger: true }))) return;
    try {
      const body = { ...b, items: b.items, status };
      const out = await withCapacity((ok) => mutate(`/bookings/${id}`, "PUT", { ...body, confirm_capacity: ok }), confirm);
      if (out) toast(`Status: ${status}`);
    } catch (e: any) { toast(e.message, "error"); }
  };

  return (
    <Screen title={b.client_name} subtitle={`${b.event_type} · ${fmtDate(b.event_date, true)}`} testID="booking-detail-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}
      right={owner ? <IconButton name="create-outline" testID="booking-edit-button" onPress={() => router.push(`/bookings/edit?id=${id}`)} /> : undefined}>
      <Segmented options={tabs} value={tab} onChange={setTab} testID="booking-tab" />
      {tab === "Overview" && (
        <>
          <Card>
            <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
              <Badge text={b.status} testID="booking-status-badge" />
              {b.quote_number ? <T v="caption">From {b.quote_number}</T> : null}
            </View>
            <Row label="Client" value={`${b.client_name} · ${b.client_phone}`} />
            <Row label="Date" value={fmtDate(b.event_date, true)} />
            <Row label="Time" value={`${fmtTime(b.start_time)} – ${fmtTime(b.end_time)}`} />
            <Row label="Venue" value={b.venue || "—"} />
            <Row label="Team" value={b.team.length ? `${b.team.length} assigned` : "None"} />
            <Row label="Preparation" value={`${b.prep_done}/${b.prep_total}`} />
            {b.notes ? <T v="caption">{b.notes}</T> : null}
          </Card>
          {b.items?.length > 0 && (
            <Card>
              <T v="label">Services</T>
              {b.items.map((i: any, n: number) => <T key={n}>• {i.description} × {i.quantity}</T>)}
            </Card>
          )}
          {owner && (
            <>
              <SelectField label="Change status" value={b.status} options={s.booking_statuses} onChange={changeStatus} testID="booking-status-select" />
              <Button icon="logo-whatsapp" title="Send booking confirmation" testID="booking-confirmation-whatsapp" onPress={() => message({ kind: "booking_confirmation", booking_id: id, recipient: b.client_name, title: "Booking confirmation" })} />
              {b.finance?.balance > 0 && <Button variant="secondary" icon="alarm-outline" title="Send payment reminder" testID="booking-payment-reminder" onPress={() => message({ kind: "payment_reminder", booking_id: id, recipient: b.client_name, title: "Payment reminder" })} />}
            </>
          )}
          <Button variant="ghost" icon="person-outline" title="Open client" onPress={() => router.push(`/clients/${b.client_id}`)} testID="booking-open-client" />
          <Section title="History">
            {data.activities.slice(0, 40).map((a: any) => (
              <View key={a.id} style={{ paddingVertical: 4 }}>
                <T>{a.action}{a.details ? ` — ${a.details}` : ""}</T>
                <T v="caption">{fmtDateTime(a.at)} · {a.by}</T>
              </View>
            ))}
          </Section>
        </>
      )}
      {tab === "Team" && <TeamTab data={data} />}
      {tab === "Money" && owner && <MoneyTab data={data} />}
      {tab === "Prep" && <PrepTab booking={b} />}
      {tab === "Delivery" && <DeliveryTab data={data} />}
      <View style={{ height: spacing.sm }} />
    </Screen>
  );
}
