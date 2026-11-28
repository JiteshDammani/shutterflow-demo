import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";

import { api, mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { useSettings, withCapacity } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, DateField, Field, Loading, Screen, SelectField, T, TimeField } from "@/src/ui";

export default function BookingEdit() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const router = useRouter();
  const { colors } = useTheme();
  const { toast, confirm } = useFeedback();
  const { data: s } = useSettings();
  const existing = useQuery<any>({ queryKey: ["booking", id], queryFn: () => api(`/bookings/${id}`), enabled: !!id });
  const clients = useQuery<any[]>({ queryKey: ["clients", "all"], queryFn: () => api("/clients") });
  const [v, setV] = useState({ client_id: "", event_type: "", event_date: "", start_time: "", end_time: "", venue: "", notes: "", total_amount: "", status: "" });
  const [items, setItems] = useState<any[]>([]);
  const [saving, setSaving] = useState(false);
  const b = existing.data?.booking;
  useEffect(() => {
    if (b) {
      setV({ client_id: b.client_id, event_type: b.event_type, event_date: b.event_date, start_time: b.start_time, end_time: b.end_time, venue: b.venue ?? "", notes: b.notes ?? "", total_amount: String(b.total_amount ?? 0), status: b.status });
      setItems(b.items ?? []);
    }
  }, [b]);
  useEffect(() => { if (s && !id) setV((p) => ({ ...p, status: p.status || s.default_booking_status })); }, [s, id]);
  const cap = useQuery<any>({
    queryKey: ["capacity", v.event_date, id], enabled: /^\d{4}-\d{2}-\d{2}$/.test(v.event_date),
    queryFn: () => api(`/capacity?event_date=${v.event_date}${id ? `&exclude_id=${id}` : ""}`),
  });
  const set = (k: keyof typeof v, x: string) => setV((p) => ({ ...p, [k]: x }));

  const save = async () => {
    const total = Number(v.total_amount || 0);
    if (isNaN(total)) return toast("Total must be a number", "error");
    setSaving(true);
    try {
      const out = await withCapacity((ok) => mutate(id ? `/bookings/${id}` : "/bookings", id ? "PUT" : "POST", { ...v, total_amount: total, items, confirm_capacity: ok }), confirm);
      if (out) { toast(id ? "Booking updated" : "Booking created"); router.replace(`/bookings/${(out as any).id}`); }
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  if (id && existing.isLoading) return <Screen title="Booking"><Loading /></Screen>;
  const c = cap.data;
  return (
    <Screen title={id ? "Edit booking" : "New booking"} testID="booking-edit-screen" footer={<Button style={{ flex: 1 }} title="Save booking" loading={saving} onPress={save} testID="booking-save-button" />}>
      <SelectField label="Client *" value={v.client_id} searchable onChange={(x) => set("client_id", x)} testID="booking-client-select" options={(clients.data ?? []).map((cl) => ({ label: cl.name, value: cl.id, sub: cl.phone }))} />
      {!id && <Button small variant="ghost" icon="person-add-outline" title="Register a new client first" onPress={() => router.push("/clients/edit")} testID="booking-new-client-link" />}
      <SelectField label="Event type *" value={v.event_type} options={s?.event_types ?? []} onChange={(x) => set("event_type", x)} testID="booking-event-type-select" />
      <DateField label="Event date *" value={v.event_date} onChange={(x) => set("event_date", x)} testID="booking-event-date" />
      {c && (
        <Card testID="booking-capacity-info" style={{ backgroundColor: c.full ? colors.errorSoft : c.count ? colors.warningSoft : colors.successSoft }}>
          <T color={c.full ? colors.error : c.count ? colors.warning : colors.success}>
            {c.full ? `Full: ${c.count}/${c.limit} bookings on this date.` : c.count ? `${c.count} already booked · ${c.remaining} slot${c.remaining === 1 ? "" : "s"} left (limit ${c.limit}).` : `Free date · limit ${c.limit} per day.`}
          </T>
          {c.bookings.map((x: any) => <T key={x.id} v="caption">• {x.client_name} ({x.event_type})</T>)}
          <T v="caption">Counts statuses: {c.counted_statuses.join(", ")}</T>
        </Card>
      )}
      <View style={{ flexDirection: "row", gap: spacing.sm }}>
        <TimeField label="Start *" value={v.start_time} onChange={(x) => set("start_time", x)} testID="booking-start-time" />
        <TimeField label="End *" value={v.end_time} onChange={(x) => set("end_time", x)} testID="booking-end-time" />
      </View>
      <Field label="Venue" value={v.venue} onChangeText={(x) => set("venue", x)} testID="booking-venue-input" />
      <Field label="Total agreed amount" value={v.total_amount} onChangeText={(x) => set("total_amount", x)} keyboardType="decimal-pad" testID="booking-total-input" hint={items.length ? `${items.length} line items from the quotation are kept` : undefined} />
      <SelectField label="Status" value={v.status} options={s?.booking_statuses ?? []} onChange={(x) => set("status", x)} testID="booking-status-select" />
      <Field label="Notes" value={v.notes} onChangeText={(x) => set("notes", x)} multiline testID="booking-notes-input" />
    </Screen>
  );
}
