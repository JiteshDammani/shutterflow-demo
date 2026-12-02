import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";

import { api, ApiError, mutate } from "@/src/api";
import { ClientFields, emptyClient } from "@/src/components/client-fields";
import { blankEvent, EventCard, EventDraft, EventSummaryCard, fromServer, toPayload, validateEvent } from "@/src/components/event-editor";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { Button, ErrorView, Loading, Screen, Section, T } from "@/src/ui";

/** Loads the client (when editing) and the settings, then shows the form filled from them. */
export default function ClientEdit() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { data: settings } = useSettings();
  const existing = useQuery<any>({ queryKey: ["client", id], queryFn: () => api(`/clients/${id}`), enabled: !!id });
  const title = id ? "Edit client" : "New client";
  if (existing.isError) return <Screen title={title}><ErrorView message={(existing.error as Error).message} onRetry={() => existing.refetch()} /></Screen>;
  if (!settings || (id && !existing.data)) return <Screen title={title}><Loading /></Screen>;
  return <ClientForm id={id} data={existing.data} settings={settings} />;
}

function ClientForm({ id, data, settings }: { id?: string; data?: any; settings: any }) {
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  const subEvents: Record<string, string[]> = settings.sub_events ?? {};
  const eventTypes: string[] = settings.event_types ?? [];
  const crewRoles: string[] = settings.crew_roles ?? [];
  const all: any[] = data?.events ?? [];
  const [v, setV] = useState(() => (data?.client ? (Object.fromEntries(Object.keys(emptyClient).map((k) => [k, data.client[k] ?? ""])) as typeof emptyClient) : emptyClient));
  // events that can still be changed here; a new client starts with one empty event card
  const [events, setEvents] = useState<EventDraft[]>(() => (id ? all.filter((e) => !e.booking_id).map((e) => fromServer(e, subEvents)) : [blankEvent(undefined, "")]));
  const locked = all.filter((e) => e.booking_id); // events that are already inside a booking
  const [saving, setSaving] = useState(false);

  const set = (k: keyof typeof emptyClient, val: string) => setV((p) => ({ ...p, [k]: val }));
  const setEvent = (i: number, e: EventDraft) => setEvents((p) => p.map((x, n) => (n === i ? e : x)));
  const addEvent = () => setEvents((p) => [...p, blankEvent(p[p.length - 1], eventTypes[0] ?? "")]);

  const save = async (force = false, overlap = false): Promise<void> => {
    for (let i = 0; i < events.length; i++) {
      const bad = validateEvent(events[i], i);
      if (bad) return toast(bad, "error");
    }
    setSaving(true);
    try {
      // the client's own event fields are derived by the server from the events
      const body = { ...v, event_type: "", event_date: "", start_time: "", end_time: "", venue: "", events: events.map(toPayload), force_new: force, confirm_overlap: overlap };
      const out = await mutate(id ? `/clients/${id}` : "/clients", id ? "PUT" : "POST", body);
      toast(id ? "Client updated" : "Client saved");
      router.replace(`/clients/${out.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "duplicate_client") {
        const m = e.data.matches[0];
        const create = await confirm({ title: "Possible duplicate", message: `${e.message}\n\nExisting: ${m.name} (${m.phone})`, confirmText: id ? "Save anyway" : "Create new anyway", cancelText: "Open existing" });
        if (create) return save(true, overlap);
        router.replace(`/clients/${m.id}`);
      } else if (e instanceof ApiError && e.code === "event_overlap") {
        const go = await confirm({ title: "Events overlap", message: `${(e.data?.overlaps ?? []).join("\n")}\n\nSave anyway?`, confirmText: "Save anyway", cancelText: "Go back" });
        if (go) return save(force, true);
      } else toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Screen title={id ? "Edit client" : "New client"} testID="client-edit-screen" footer={<Button style={{ flex: 1 }} title="Save client" loading={saving} onPress={() => save()} testID="client-save-button" />}>
      <ClientFields v={v} set={set} settings={settings} part="contact" />
      <Section title={`Events (${events.length + locked.length})`} testID="client-events-section">
        {locked.map((e, i) => <EventSummaryCard key={e.id} e={e} index={i} footer={<T v="caption">Part of a booking. Change it from the booking.</T>} />)}
        {events.map((e, i) => (
          <EventCard key={e.key} ev={e} index={i} subEvents={subEvents} eventTypes={eventTypes} crewRoles={crewRoles}
            onChange={(x) => setEvent(i, x)} onRemove={() => setEvents((p) => p.filter((_, n) => n !== i))} />
        ))}
        {!events.length && !locked.length && <T v="caption">No events yet. Add one when the client has told you the date.</T>}
        <Button variant="secondary" icon="add" title="Add event" onPress={addEvent} testID="client-add-event" />
      </Section>
      <ClientFields v={v} set={set} settings={settings} part="details" />
    </Screen>
  );
}
