import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { View } from "react-native";

import { api, ApiError, mutate } from "@/src/api";
import { ClientFields, emptyClient } from "@/src/components/client-fields";
import { useFeedback } from "@/src/feedback";
import { useMoney, useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, DateField, Field, IconButton, Loading, Row, Screen, Section, Segmented, SelectField, T, TimeField } from "@/src/ui";

type Item = { description: string; service: string; kind: string; quantity: string; rate: string };
const num = (s: string) => (s.trim() === "" ? 0 : Number(s));

export default function QuoteEdit() {
  const { id, client_id } = useLocalSearchParams<{ id?: string; client_id?: string }>();
  const router = useRouter();
  const money = useMoney();
  const { colors } = useTheme();
  const { toast, confirm } = useFeedback();
  const { data: s } = useSettings();
  const existing = useQuery<any>({ queryKey: ["quote", id], queryFn: () => api(`/quotations/${id}`), enabled: !!id });
  const clients = useQuery<any[]>({ queryKey: ["clients", "all"], queryFn: () => api("/clients") });
  const [mode, setMode] = useState(client_id || id ? "Existing" : "New client");
  const [clientId, setClientId] = useState(client_id ?? "");
  const [nc, setNc] = useState(emptyClient);
  const [ev, setEv] = useState({ event_type: "", event_date: "", start_time: "", end_time: "", venue: "", details: "" });
  const [items, setItems] = useState<Item[]>([]);
  const [disc, setDisc] = useState({ discount: "", discount_type: "amount", advance_amount: "", notes: "", terms: "" });
  const [saving, setSaving] = useState(false);
  const [inited, setInited] = useState(false);

  useEffect(() => {
    if (inited || !s) return;
    const q = existing.data;
    if (id && !q) return;
    if (q) {
      setClientId(q.client_id);
      setEv({ event_type: q.event_type, event_date: q.event_date, start_time: q.start_time ?? "", end_time: q.end_time ?? "", venue: q.venue ?? "", details: q.details ?? "" });
      setItems(q.items.map((i: any) => ({ ...i, quantity: String(i.quantity), rate: String(i.rate) })));
      setDisc({ discount: q.discount ? String(q.discount) : "", discount_type: q.discount_type, advance_amount: q.advance_amount ? String(q.advance_amount) : "", notes: q.notes ?? "", terms: q.terms ?? "" });
    } else {
      setDisc((d) => ({ ...d, notes: s.quote_notes ?? "", terms: s.quote_terms ?? "" }));
    }
    setInited(true);
  }, [s, existing.data, id, inited]);

  // prefill event fields from a selected client's inquiry details
  useEffect(() => {
    if (id || !clientId) return;
    const c = clients.data?.find((x) => x.id === clientId);
    if (c) setEv((e) => ({ event_type: e.event_type || c.event_type || "", event_date: e.event_date || c.event_date || "", start_time: e.start_time || c.start_time || "", end_time: e.end_time || c.end_time || "", venue: e.venue || c.venue || "", details: e.details || c.requirements || "" }));
  }, [clientId, clients.data, id]);

  const totals = useMemo(() => {
    const sub = items.reduce((a, i) => a + num(i.quantity) * num(i.rate), 0);
    const d = disc.discount_type === "percent" ? (sub * num(disc.discount)) / 100 : num(disc.discount);
    const tax = ((sub - d) * Number(s?.tax_percent ?? 0)) / 100;
    return { sub, d, tax, total: sub - d + tax };
  }, [items, disc, s]);

  const setItem = (i: number, k: keyof Item, v: string) => setItems((p) => p.map((x, n) => (n === i ? { ...x, [k]: v } : x)));
  const addService = (name: string) => { const sv = s?.services.find((x: any) => x.name === name); setItems((p) => [...p, { description: name, service: name, kind: "service", quantity: "1", rate: String(sv?.rate ?? 0) }]); };
  const addPackage = (name: string) => { const pk = s?.packages.find((x: any) => x.name === name); setItems((p) => [...p, { description: `${name}${pk?.description ? ` — ${pk.description}` : ""}`, service: name, kind: "package", quantity: "1", rate: String(pk?.price ?? 0) }]); };

  const save = async (force = false) => {
    const bad = items.find((i) => isNaN(num(i.quantity)) || isNaN(num(i.rate)));
    if (bad) return toast("Quantity and rate must be numbers", "error");
    if (mode === "Existing" && !clientId) return toast("Select a client", "error");
    setSaving(true);
    const body: any = {
      ...ev, ...disc, discount: num(disc.discount), advance_amount: num(disc.advance_amount),
      items: items.map((i) => ({ ...i, quantity: num(i.quantity), rate: num(i.rate) })),
      ...(mode === "Existing" ? { client_id: clientId } : { new_client: { ...nc, force_new: force } }),
    };
    try {
      const out = await mutate(id ? `/quotations/${id}` : "/quotations", id ? "PUT" : "POST", body);
      toast(id ? "Quotation updated" : `Quotation ${out.number} saved as draft`);
      router.replace(`/quotes/${out.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "duplicate_client") {
        const m = e.data.matches[0];
        const useExisting = await confirm({ title: "Client already exists", message: `${m.name} (${m.phone}) already has this number. Link the quotation to the existing client?`, confirmText: "Use existing", cancelText: "Create new client" });
        if (useExisting) { setMode("Existing"); setClientId(m.id); toast("Linked to existing client — tap Save again", "info"); }
        else return save(true);
      } else toast((e as Error).message, "error");
    } finally { setSaving(false); }
  };

  if (!inited) return <Screen title="Quotation"><Loading /></Screen>;
  return (
    <Screen title={id ? `Edit ${existing.data?.number}` : "New quotation"} testID="quote-edit-screen"
      footer={<><View style={{ flex: 1, justifyContent: "center" }}><T v="caption">Total</T><T v="h2" testID="quote-edit-total">{money(totals.total)}</T></View>
        <Button style={{ flex: 1 }} title="Save draft" loading={saving} onPress={() => save()} testID="quote-save-button" /></>}>
      {existing.data && existing.data.status !== s?.quote_draft_status && <T v="caption" color={colors.warning}>Editing a sent quotation saves the previous version in history and creates revision {existing.data.revision + 1}.</T>}
      <Section title="Client">
        {!id && <Segmented options={["New client", "Existing"]} value={mode} onChange={setMode} testID="quote-client-mode" />}
        {mode === "Existing" ? (
          <SelectField label="Client *" value={clientId} searchable testID="quote-client-select" onChange={setClientId}
            options={(clients.data ?? []).map((c) => ({ label: c.name, value: c.id, sub: c.phone }))} />
        ) : (
          <ClientFields compact v={nc} set={(k, v) => setNc((p) => ({ ...p, [k]: v }))} settings={s} />
        )}
      </Section>
      <Section title="Event">
        <SelectField label="Event type *" value={ev.event_type} options={s?.event_types ?? []} onChange={(v) => setEv({ ...ev, event_type: v })} testID="quote-event-type-select" />
        <DateField label="Event date *" value={ev.event_date} onChange={(v) => setEv({ ...ev, event_date: v })} testID="quote-event-date" />
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          <TimeField label="Start" value={ev.start_time} onChange={(v) => setEv({ ...ev, start_time: v })} testID="quote-start-time" />
          <TimeField label="End" value={ev.end_time} onChange={(v) => setEv({ ...ev, end_time: v })} testID="quote-end-time" />
        </View>
        <Field label="Venue" value={ev.venue} onChangeText={(v) => setEv({ ...ev, venue: v })} testID="quote-venue-input" />
        <Field label="Details / requirements" value={ev.details} onChangeText={(v) => setEv({ ...ev, details: v })} multiline testID="quote-details-input" />
      </Section>
      <Section title={`Items (${items.length})`}>
        {items.map((it, i) => (
          <Card key={i} testID={`quote-item-${i}`}>
            <View style={{ flexDirection: "row", alignItems: "flex-start" }}>
              <View style={{ flex: 1 }}><Field label={`Item ${i + 1}${it.kind !== "service" ? ` (${it.kind})` : ""}`} value={it.description} onChangeText={(v) => setItem(i, "description", v)} testID={`quote-item-${i}-description`} /></View>
              <IconButton name="trash-outline" color={colors.error} testID={`quote-item-${i}-remove`} onPress={() => setItems((p) => p.filter((_, n) => n !== i))} />
            </View>
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              <View style={{ flex: 1 }}><Field label="Qty" value={it.quantity} onChangeText={(v) => setItem(i, "quantity", v)} keyboardType="decimal-pad" testID={`quote-item-${i}-qty`} /></View>
              <View style={{ flex: 2 }}><Field label="Rate" value={it.rate} onChangeText={(v) => setItem(i, "rate", v)} keyboardType="decimal-pad" testID={`quote-item-${i}-rate`} /></View>
            </View>
            <Row label="Amount" value={money(num(it.quantity) * num(it.rate))} />
          </Card>
        ))}
        <SelectField label="Add service" value="" placeholder="Choose a service" options={(s?.services ?? []).map((x: any) => ({ label: x.name, value: x.name, sub: money(x.rate) }))} onChange={addService} testID="quote-add-service" />
        {(s?.packages ?? []).length > 0 && <SelectField label="Add package" value="" placeholder="Choose a package" options={s!.packages.map((x: any) => ({ label: x.name, value: x.name, sub: `${money(x.price)} · ${x.description}` }))} onChange={addPackage} testID="quote-add-package" />}
        {s?.allow_custom_items && <Button variant="secondary" icon="add" title="Add custom item" testID="quote-add-custom" onPress={() => setItems((p) => [...p, { description: "", service: "", kind: "custom", quantity: "1", rate: "" }])} />}
      </Section>
      <Section title="Pricing">
        <View style={{ flexDirection: "row", gap: spacing.sm, alignItems: "flex-end" }}>
          <View style={{ flex: 1 }}><Field label="Discount" value={disc.discount} onChangeText={(v) => setDisc({ ...disc, discount: v })} keyboardType="decimal-pad" testID="quote-discount-input" /></View>
          <View style={{ flex: 1 }}><Segmented options={["amount", "percent"]} value={disc.discount_type} onChange={(v) => setDisc({ ...disc, discount_type: v })} testID="quote-discount-type" /></View>
        </View>
        <Field label="Advance to confirm (optional)" value={disc.advance_amount} onChangeText={(v) => setDisc({ ...disc, advance_amount: v })} keyboardType="decimal-pad" testID="quote-advance-input" />
        <Card>
          <Row label="Subtotal" value={money(totals.sub)} />
          {totals.d ? <Row label="Discount" value={`- ${money(totals.d)}`} /> : null}
          {totals.tax ? <Row label={`${s?.tax_label} (${s?.tax_percent}%)`} value={money(totals.tax)} /> : null}
          <Row label="Total" value={money(totals.total)} strong />
        </Card>
        <Field label="Notes" value={disc.notes} onChangeText={(v) => setDisc({ ...disc, notes: v })} multiline testID="quote-notes-input" />
        <Field label="Terms & conditions" value={disc.terms} onChangeText={(v) => setDisc({ ...disc, terms: v })} multiline testID="quote-terms-input" />
      </Section>
    </Screen>
  );
}
