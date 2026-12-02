import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { View } from "react-native";

import { api, ApiError, mutate } from "@/src/api";
import { ClientFields, emptyClient } from "@/src/components/client-fields";
import { blankEvent, CrewCounters, EventCard, EventDraft, EventSummaryCard, recordToRoles, RoleRecord, rolesToRecord, toPayload, validateEvent } from "@/src/components/event-editor";
import { useFeedback } from "@/src/feedback";
import { useMoney, useSettings } from "@/src/hooks";
import { useTheme } from "@/src/theme";
import { Button, Card, ErrorView, Field, Loading, Row, Screen, Section, Segmented, SelectField, T } from "@/src/ui";

const num = (s: string) => (s.trim() === "" ? 0 : Number(s));

/** Loads the quotation (when editing) and the settings, then shows the form filled from them. */
export default function QuoteEdit() {
  const { id, client_id } = useLocalSearchParams<{ id?: string; client_id?: string }>();
  const { data: s } = useSettings();
  const existing = useQuery<any>({ queryKey: ["quote", id], queryFn: () => api(`/quotations/${id}`), enabled: !!id });
  if (existing.isError) return <Screen title="Quotation"><ErrorView message={(existing.error as Error).message} onRetry={() => existing.refetch()} /></Screen>;
  if (!s || (id && !existing.data)) return <Screen title="Quotation"><Loading /></Screen>;
  return <QuoteForm id={id} presetClient={client_id} s={s} quote={existing.data} />;
}

function QuoteForm({ id, presetClient, s, quote }: { id?: string; presetClient?: string; s: any; quote?: any }) {
  const router = useRouter();
  const money = useMoney();
  const { colors } = useTheme();
  const { toast, confirm } = useFeedback();
  const clients = useQuery<any[]>({ queryKey: ["clients", "all"], queryFn: () => api("/clients") });
  const [mode, setMode] = useState(presetClient || id ? "Existing" : "New client");
  const [clientId, setClientId] = useState(presetClient ?? quote?.client_id ?? "");
  const [nc, setNc] = useState(emptyClient);
  const [ncEvents, setNcEvents] = useState<EventDraft[]>(() => [blankEvent(undefined, "")]); // events of a NEW client
  const [crews, setCrews] = useState<Record<string, RoleRecord>>({}); // crew edited here for the client's existing events, by event id
  const [details, setDetails] = useState<string>(quote?.details ?? "");
  const [services, setServices] = useState<string[]>(() => (quote?.items ?? []).filter((i: any) => i.kind === "addon").map((i: any) => i.description));
  const [finalAmount, setFinalAmount] = useState<string>(quote ? String(quote.total) : "");
  const [disc, setDisc] = useState(() => quote ? { notes: quote.notes ?? "", terms: quote.terms ?? "" } : { notes: s.quote_notes ?? "", terms: s.quote_terms ?? "" });
  const [saving, setSaving] = useState(false);

  // events of the selected client that are not in a booking yet (when editing, the quotation already carries them)
  const clientQ = useQuery<any>({ queryKey: ["client", clientId], queryFn: () => api(`/clients/${clientId}`), enabled: mode === "Existing" && !!clientId && !id });
  const clientEvents: any[] | undefined = clientQ.data?.events;
  const events: any[] = useMemo(() => (id ? quote?.events ?? [] : (clientEvents ?? []).filter((e: any) => !e.booking_id)), [id, quote, clientEvents]);
  const crewRoles: string[] = s.crew_roles ?? [];
  const crewOf = (e: any): RoleRecord => crews[e.id] ?? rolesToRecord(e.roles);
  const subEvents: Record<string, string[]> = s.sub_events ?? {};
  const eventTypes: string[] = s.event_types ?? [];

  // tentative amount: every crew member of every event x the rate of their role
  const estimate = useMemo(() => {
    const byRole: Record<string, number> = {};
    const crewsOf: RoleRecord[] = mode === "Existing" ? events.map((e) => crews[e.id] ?? rolesToRecord(e.roles)) : ncEvents.map((d) => d.crew);
    crewsOf.forEach((c) => Object.entries(c).forEach(([r, n]) => { if (n > 0) byRole[r] = (byRole[r] ?? 0) + n; }));
    const lines = Object.entries(byRole).map(([role, count]) => ({ role, count, rate: Number(s.crew_rates?.[role] ?? 0) }));
    return { lines, people: lines.reduce((a, l) => a + l.count, 0), total: lines.reduce((a, l) => a + l.count * l.rate, 0) };
  }, [mode, events, crews, ncEvents, s.crew_rates]);

  const setNcEvent = (i: number, e: EventDraft) => setNcEvents((p) => p.map((x, n) => (n === i ? e : x)));

  const save = async (force = false, overlap = false): Promise<void> => {
    const amount = num(finalAmount);
    if (isNaN(amount) || amount <= 0) return toast("Enter the final amount", "error");
    if (mode === "Existing") {
      if (!clientId) return toast("Select a client", "error");
      if (!events.length) return toast("This client has no events yet. Add the events on the client screen first.", "error");
    } else {
      if (!ncEvents.length) return toast("Add at least one event", "error");
      for (let i = 0; i < ncEvents.length; i++) {
        const p = validateEvent(ncEvents[i], i);
        if (p) return toast(p, "error");
      }
    }
    setSaving(true);
    const common = { details, notes: disc.notes, terms: disc.terms, services, final_amount: amount };
    const body: any = mode === "Existing"
      ? { ...common, client_id: clientId, events: events.map((e) => ({ event_id: e.id, roles: recordToRoles(crewOf(e)) })) }
      : { ...common, new_client: { ...nc, event_type: "", event_date: "", start_time: "", end_time: "", venue: "", force_new: force, confirm_overlap: overlap, events: ncEvents.map(toPayload) } };
    try {
      const out = await mutate(id ? `/quotations/${id}` : "/quotations", id ? "PUT" : "POST", body);
      toast(id ? "Quotation updated" : `Quotation ${out.number} saved as draft`);
      router.replace(`/quotes/${out.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "duplicate_client") {
        const m = e.data.matches[0];
        const useExisting = await confirm({ title: "Client already exists", message: `${m.name} (${m.phone}) already has this number. Link the quotation to the existing client?`, confirmText: "Use existing", cancelText: "Create new client" });
        if (useExisting) { setMode("Existing"); setClientId(m.id); toast("Linked to existing client — tap Save again", "info"); }
        else return save(true, overlap);
      } else if (e instanceof ApiError && e.code === "event_overlap") {
        const go = await confirm({ title: "Events overlap", message: `${(e.data?.overlaps ?? []).join("\n")}\n\nSave anyway?`, confirmText: "Save anyway", cancelText: "Go back" });
        if (go) return save(force, true);
      } else toast((e as Error).message, "error");
    } finally { setSaving(false); }
  };

  return (
    <Screen title={id ? `Edit ${quote?.number}` : "New quotation"} testID="quote-edit-screen"
      footer={<><View style={{ flex: 1, justifyContent: "center" }}><T v="caption">Final amount</T><T v="h2" testID="quote-edit-total">{money(num(finalAmount) || 0)}</T></View>
        <Button style={{ flex: 1 }} title="Save draft" loading={saving} onPress={() => save()} testID="quote-save-button" /></>}>
      {quote && quote.status !== s.quote_draft_status && <T v="caption" color={colors.warning}>Editing a sent quotation saves the previous version in history and creates revision {quote.revision + 1}.</T>}
      <Section title="Client">
        {!id && <Segmented options={["New client", "Existing"]} value={mode} onChange={setMode} testID="quote-client-mode" />}
        {mode === "Existing" ? (
          <SelectField label="Client *" value={clientId} searchable testID="quote-client-select" onChange={setClientId}
            options={(clients.data ?? []).map((c) => ({ label: c.name, value: c.id, sub: c.phone }))} />
        ) : (
          <ClientFields compact v={nc} set={(k, v) => setNc((p) => ({ ...p, [k]: v }))} settings={s} />
        )}
      </Section>
      <Section title={`Events & crew (${mode === "Existing" ? events.length : ncEvents.length})`} testID="quote-events-section">
        {mode === "Existing" ? (
          !clientId ? <T v="caption">Select a client to see their events.</T>
          : clientQ.isLoading ? <Loading />
          : !events.length ? (
            <Card>
              <T>This client has no events yet.</T>
              <Button variant="secondary" icon="add" title="Add events to the client" testID="quote-add-client-events" onPress={() => router.push(`/clients/edit?id=${clientId}`)} />
            </Card>
          ) : events.map((e, i) => (
            <EventSummaryCard key={e.id} e={e} index={i} hideCrew
              footer={<CrewCounters roles={crewRoles} value={crewOf(e)} testID={`quote-crew-${i}`} onChange={(r) => setCrews((p) => ({ ...p, [e.id]: r }))} />} />
          ))
        ) : (
          <>
            {ncEvents.map((d, i) => (
              <EventCard key={d.key} ev={d} index={i} subEvents={subEvents} eventTypes={eventTypes} crewRoles={crewRoles} onChange={(x) => setNcEvent(i, x)} onRemove={() => setNcEvents((p) => p.filter((_, n) => n !== i))} />
            ))}
            <Button variant="secondary" icon="add" title="Add event" testID="quote-add-event" onPress={() => setNcEvents((p) => [...p, blankEvent(p[p.length - 1], eventTypes[0] ?? "")])} />
          </>
        )}
        <Field label="Details / requirements" value={details} onChangeText={setDetails} multiline testID="quote-details-input" />
      </Section>
      <Section title="Services">
        <SelectField multi label="Services included" value={services} options={s.addon_services ?? []} onChange={setServices} testID="quote-services-select" />
        <T v="caption">Listed by name on the quotation. No prices are shown for them.</T>
      </Section>
      <Section title="Amount">
        <Card testID="quote-estimate">
          <T v="label">Tentative amount (crew × rate)</T>
          {estimate.lines.length ? estimate.lines.map((l) => <Row key={l.role} label={`${l.role}: ${l.count} × ${money(l.rate)}`} value={money(l.count * l.rate)} />) : <T v="caption">Add crew to the events above to get an estimate.</T>}
          {estimate.lines.length > 0 && <Row label={`Total for ${estimate.people} crew`} value={money(estimate.total)} strong testID="quote-estimate-total" />}
          {estimate.total > 0 && <Button small variant="secondary" icon="checkmark" title="Use this amount" testID="quote-use-estimate" onPress={() => setFinalAmount(String(estimate.total))} />}
        </Card>
        <Field label="Final amount *" value={finalAmount} onChangeText={setFinalAmount} keyboardType="decimal-pad" testID="quote-final-amount-input" hint="The only amount the client sees. You decide it; the estimate is just a guide." />
        <Field label="Notes" value={disc.notes} onChangeText={(v) => setDisc({ ...disc, notes: v })} multiline testID="quote-notes-input" />
        <Field label="Terms & conditions" value={disc.terms} onChangeText={(v) => setDisc({ ...disc, terms: v })} multiline testID="quote-terms-input" />
      </Section>
    </Screen>
  );
}
