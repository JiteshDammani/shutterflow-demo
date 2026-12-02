import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";

import { api, ApiError, mutate } from "@/src/api";
import { blankEvent, EventCard, EventDraft, fromServer, toPayload, validateEvent } from "@/src/components/event-editor";
import { useFeedback } from "@/src/feedback";
import { useSettings, withCapacity } from "@/src/hooks";
import { useTheme } from "@/src/theme";
import { Button, Card, ErrorView, Field, Loading, Screen, Section, SelectField, T } from "@/src/ui";

/** Loads the booking (when editing) and the settings, then shows the form filled from them. */
export default function BookingEdit() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { data: s } = useSettings();
  const existing = useQuery<any>({ queryKey: ["booking", id], queryFn: () => api(`/bookings/${id}`), enabled: !!id });
  if (existing.isError) return <Screen title="Booking"><ErrorView message={(existing.error as Error).message} onRetry={() => existing.refetch()} /></Screen>;
  if (!s || (id && !existing.data)) return <Screen title="Booking"><Loading /></Screen>;
  return <BookingForm id={id} s={s} booking={existing.data?.booking} />;
}

/** Capacity of one day: a booking uses one slot on each day it has events. */
function CapacityNote({ date, excludeId }: { date: string; excludeId?: string }) {
  const { colors } = useTheme();
  const cap = useQuery<any>({ queryKey: ["capacity", date, excludeId], enabled: /^\d{4}-\d{2}-\d{2}$/.test(date), queryFn: () => api(`/capacity?event_date=${date}${excludeId ? `&exclude_id=${excludeId}` : ""}`) });
  const c = cap.data;
  if (!c) return null;
  return (
    <Card testID={`booking-capacity-${date}`} style={{ backgroundColor: c.full ? colors.errorSoft : c.count ? colors.warningSoft : colors.successSoft }}>
      <T color={c.full ? colors.error : c.count ? colors.warning : colors.success}>
        {c.full ? `${date}: full, ${c.count}/${c.limit} bookings.` : c.count ? `${date}: ${c.count} already booked · ${c.remaining} slot${c.remaining === 1 ? "" : "s"} left (limit ${c.limit}).` : `${date}: free · limit ${c.limit} per day.`}
      </T>
      {c.bookings.map((x: any) => <T key={x.id} v="caption">• {x.client_name} ({x.event_type})</T>)}
    </Card>
  );
}

function BookingForm({ id, s, booking: b }: { id?: string; s: any; booking?: any }) {
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  const clients = useQuery<any[]>({ queryKey: ["clients", "all"], queryFn: () => api("/clients") });
  const subEvents: Record<string, string[]> = s.sub_events ?? {};
  const eventTypes: string[] = s.event_types ?? [];
  const crewRoles: string[] = s.crew_roles ?? [];
  const [clientId, setClientId] = useState<string>(b?.client_id ?? "");
  const [v, setV] = useState({ notes: b?.notes ?? "", total_amount: String(b?.total_amount ?? 0), status: b?.status ?? s.default_booking_status });
  const [items] = useState<any[]>(b?.items ?? []);
  const [events, setEvents] = useState<EventDraft[]>(() => (b ? (b.events ?? []).map((e: any) => fromServer(e, subEvents)) : [blankEvent(undefined, "")]));
  const [saving, setSaving] = useState(false);
  const set = (k: keyof typeof v, x: string) => setV((p) => ({ ...p, [k]: x }));
  const setEvent = (i: number, e: EventDraft) => setEvents((p) => p.map((x, n) => (n === i ? e : x)));
  const dates = [...new Set(events.map((e) => e.event_date).filter(Boolean))].sort();

  // a new booking starts from the events the client has already told you about (not booked yet)
  const pickClient = async (cid: string) => {
    setClientId(cid);
    if (id) return;
    try {
      const c = await api(`/clients/${cid}`);
      const open = (c.events ?? []).filter((e: any) => !e.booking_id).map((e: any) => fromServer(e, subEvents));
      setEvents(open.length ? open : [blankEvent(undefined, "")]);
    } catch { /* keep what is on screen */ }
  };

  const save = async (overlap = false): Promise<void> => {
    const total = Number(v.total_amount || 0);
    if (isNaN(total)) return toast("Total must be a number", "error");
    if (!clientId) return toast("Select a client", "error");
    if (!events.length) return toast("A booking needs at least one event", "error");
    for (let i = 0; i < events.length; i++) {
      const bad = validateEvent(events[i], i);
      if (bad) return toast(bad, "error");
    }
    setSaving(true);
    try {
      const out = await withCapacity((ok) => mutate(id ? `/bookings/${id}` : "/bookings", id ? "PUT" : "POST",
        { client_id: clientId, ...v, total_amount: total, items, events: events.map(toPayload), confirm_capacity: ok, confirm_overlap: overlap }), confirm);
      if (out) { toast(id ? "Booking updated" : "Booking created"); router.replace(`/bookings/${(out as any).id}`); }
    } catch (e) {
      if (e instanceof ApiError && e.code === "event_overlap") {
        const go = await confirm({ title: "Events overlap", message: `${(e.data?.overlaps ?? []).join("\n")}\n\nSave anyway?`, confirmText: "Save anyway", cancelText: "Go back" });
        if (go) return save(true);
      } else toast((e as Error).message, "error");
    } finally { setSaving(false); }
  };

  return (
    <Screen title={id ? "Edit booking" : "New booking"} testID="booking-edit-screen" footer={<Button style={{ flex: 1 }} title="Save booking" loading={saving} onPress={() => save()} testID="booking-save-button" />}>
      <SelectField label="Client *" value={clientId} searchable onChange={pickClient} testID="booking-client-select" options={(clients.data ?? []).map((cl) => ({ label: cl.name, value: cl.id, sub: cl.phone }))} />
      {!id && <Button small variant="ghost" icon="person-add-outline" title="Register a new client first" onPress={() => router.push("/clients/edit")} testID="booking-new-client-link" />}
      <Section title={`Events (${events.length})`} testID="booking-events-section">
        {events.map((e, i) => (
          <EventCard key={e.key} ev={e} index={i} subEvents={subEvents} eventTypes={eventTypes} crewRoles={crewRoles} onChange={(x) => setEvent(i, x)} onRemove={() => setEvents((p) => p.filter((_, n) => n !== i))} />
        ))}
        <Button variant="secondary" icon="add" title="Add event" onPress={() => setEvents((p) => [...p, blankEvent(p[p.length - 1], eventTypes[0] ?? "")])} testID="booking-add-event" />
        {dates.map((d) => <CapacityNote key={d} date={d} excludeId={id} />)}
        <T v="caption">Counts statuses: {(s.capacity_statuses ?? []).join(", ")}. One booking uses one slot on each day it has events.</T>
      </Section>
      <Field label="Total agreed amount" value={v.total_amount} onChangeText={(x) => set("total_amount", x)} keyboardType="decimal-pad" testID="booking-total-input" hint={items.length ? `${items.length} line items from the quotation are kept` : undefined} />
      <SelectField label="Status" value={v.status} options={s.booking_statuses ?? []} onChange={(x) => set("status", x)} testID="booking-status-select" />
      <Field label="Notes" value={v.notes} onChangeText={(x) => set("notes", x)} multiline testID="booking-notes-input" />
    </Screen>
  );
}
