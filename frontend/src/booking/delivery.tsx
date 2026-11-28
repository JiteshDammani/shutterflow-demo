import { useState } from "react";
import { Linking, View } from "react-native";

import { mutate } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { useFeedback } from "@/src/feedback";
import { fmtDate, fmtDateTime, todayISO, useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Button, Card, DateField, Field, IconButton, Section, SelectField, Sheet, T } from "@/src/ui";

const URL_RE = /^https?:\/\/[^\s/$.?#][^\s]*\.[^\s]{2,}$/i;

export function DeliveryTab({ data }: { data: any }) {
  const b = data.booking;
  const owner = useIsOwner();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast, confirm, message } = useFeedback();
  const [dForm, setDForm] = useState<any>(null);
  const [lForm, setLForm] = useState<any>(null);
  const [hist, setHist] = useState<any>(null);
  const hasLinks = data.deliverables.some((d: any) => d.links.length);

  const saveD = async () => {
    try {
      const body = { type: dForm.type, stage: dForm.stage, due_date: dForm.due_date, delivered_date: dForm.delivered_date, notes: dForm.notes };
      await mutate(dForm.id ? `/deliverables/${dForm.id}` : `/bookings/${b.id}/deliverables`, dForm.id ? "PUT" : "POST", body);
      toast("Deliverable saved"); setDForm(null);
    } catch (e: any) { toast(e.message, "error"); }
  };
  const saveL = async () => {
    if (!URL_RE.test(lForm.url.trim())) return toast("Enter a full link starting with https://", "error");
    try {
      const body = { label: lForm.label, url: lForm.url.trim(), shared_date: lForm.shared_date, expiry_date: lForm.expiry_date, notes: lForm.notes };
      await mutate(lForm.id ? `/deliverables/${lForm.did}/links/${lForm.id}` : `/deliverables/${lForm.did}/links`, lForm.id ? "PUT" : "POST", body);
      toast(lForm.id ? "Link replaced (old one kept in history)" : "Link added"); setLForm(null);
    } catch (e: any) { toast(e.message, "error"); }
  };
  return (
    <>
      <T v="caption">Track each deliverable through its stages and store share links (e.g. Google Drive). Files are not uploaded by the app — paste links you have shared.</T>
      {data.deliverables.length === 0 && <T v="caption">No deliverables yet.</T>}
      {data.deliverables.map((d: any) => (
        <Card key={d.id} testID={`deliverable-${d.id}`}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
            <T v="h3" style={{ flex: 1 }}>{d.type}</T>
            <Badge text={d.stage} testID={`deliverable-${d.id}-stage`} />
            <IconButton name="create-outline" testID={`deliverable-${d.id}-edit`} onPress={() => setDForm({ ...d })} />
          </View>
          <T v="caption">Due {fmtDate(d.due_date)}{d.delivered_date ? ` · delivered ${fmtDate(d.delivered_date)}` : ""}</T>
          {d.notes ? <T v="caption">{d.notes}</T> : null}
          {d.links.map((l: any) => (
            <View key={l.id} style={{ flexDirection: "row", alignItems: "center", borderTopWidth: 1, borderTopColor: colors.divider, paddingTop: spacing.xs }}>
              <View style={{ flex: 1 }}>
                <T>{l.label}</T>
                <T v="caption" numberOfLines={1}>{l.url}</T>
                <T v="caption">{l.shared_date ? `Shared ${fmtDate(l.shared_date)}` : "Not shared yet"}{l.expiry_date ? ` · expires ${fmtDate(l.expiry_date)}` : ""}</T>
              </View>
              <IconButton name="open-outline" testID={`link-${l.id}-open`} onPress={() => Linking.openURL(l.url).catch(() => toast("Could not open this link", "error"))} />
              <IconButton name="create-outline" testID={`link-${l.id}-edit`} onPress={() => setLForm({ ...l, did: d.id })} />
              <IconButton name="trash-outline" color={colors.error} testID={`link-${l.id}-delete`} onPress={async () => {
                if (await confirm({ title: "Remove link?", message: "The link is removed but kept in this deliverable's history.", confirmText: "Remove", danger: true })) {
                  try { await mutate(`/deliverables/${d.id}/links/${l.id}`, "DELETE"); toast("Link removed"); } catch (e: any) { toast(e.message, "error"); }
                }
              }} />
            </View>
          ))}
          <View style={{ flexDirection: "row", gap: spacing.sm, marginTop: spacing.xs }}>
            <Button small variant="secondary" icon="link-outline" title="Add link" testID={`deliverable-${d.id}-add-link`} onPress={() => setLForm({ did: d.id, label: d.type, url: "", shared_date: todayISO(), expiry_date: "", notes: "" })} />
            {d.link_history?.length > 0 && <Button small variant="ghost" title="History" testID={`deliverable-${d.id}-history`} onPress={() => setHist(d)} />}
          </View>
        </Card>
      ))}
      <Button variant="secondary" icon="add" title="Add deliverable" testID="add-deliverable-button" onPress={() => setDForm({ type: "", stage: s?.deliverable_stages?.[0] ?? "", due_date: "", delivered_date: "", notes: "" })} />
      <Button icon="logo-whatsapp" title="Send delivery message" disabled={!hasLinks} testID="delivery-whatsapp-button" onPress={() => message({ kind: "delivery", booking_id: b.id, recipient: b.client_name, title: "Delivery message" })} />
      {!hasLinks && <T v="caption">Add at least one link to prepare the delivery message.</T>}
      <Sheet visible={!!dForm} onClose={() => setDForm(null)} title={dForm?.id ? "Edit deliverable" : "New deliverable"}>
        {dForm && (
          <>
            <SelectField label="Type *" value={dForm.type} options={s?.deliverable_types ?? []} onChange={(v) => setDForm({ ...dForm, type: v })} testID="deliverable-type-select" />
            <SelectField label="Stage *" value={dForm.stage} options={s?.deliverable_stages ?? []} onChange={(v) => setDForm({ ...dForm, stage: v })} testID="deliverable-stage-select" />
            <DateField label="Due date" value={dForm.due_date ?? ""} onChange={(v) => setDForm({ ...dForm, due_date: v })} testID="deliverable-due-date" optional />
            <DateField label="Delivered date" value={dForm.delivered_date ?? ""} onChange={(v) => setDForm({ ...dForm, delivered_date: v })} testID="deliverable-delivered-date" optional />
            <Field label="Notes" value={dForm.notes ?? ""} onChangeText={(v) => setDForm({ ...dForm, notes: v })} testID="deliverable-notes-input" />
            <Button title="Save" onPress={saveD} testID="deliverable-save-button" />
            {dForm.id && owner && <Button variant="danger" title="Delete deliverable" testID="deliverable-delete-button" onPress={async () => {
              if (await confirm({ title: "Delete deliverable?", message: "Its links will be removed too.", confirmText: "Delete", danger: true })) {
                try { await mutate(`/deliverables/${dForm.id}`, "DELETE"); setDForm(null); toast("Deleted"); } catch (e: any) { toast(e.message, "error"); }
              }
            }} />}
          </>
        )}
      </Sheet>
      <Sheet visible={!!lForm} onClose={() => setLForm(null)} title={lForm?.id ? "Edit / replace link" : "Add link"}>
        {lForm && (
          <>
            <Field label="Link name *" value={lForm.label} onChangeText={(v) => setLForm({ ...lForm, label: v })} testID="link-label-input" />
            <Field label="URL *" value={lForm.url} onChangeText={(v) => setLForm({ ...lForm, url: v })} keyboardType="url" placeholder="https://drive.google.com/..." testID="link-url-input"
              error={lForm.url && !URL_RE.test(lForm.url.trim()) ? "Not a valid link — it must start with https://" : undefined} />
            <DateField label="Date shared" value={lForm.shared_date ?? ""} onChange={(v) => setLForm({ ...lForm, shared_date: v })} testID="link-shared-date" optional />
            <DateField label="Expiry" value={lForm.expiry_date ?? ""} onChange={(v) => setLForm({ ...lForm, expiry_date: v })} testID="link-expiry-date" optional />
            <Field label="Notes" value={lForm.notes ?? ""} onChangeText={(v) => setLForm({ ...lForm, notes: v })} testID="link-notes-input" />
            <Button title="Save link" onPress={saveL} testID="link-save-button" />
          </>
        )}
      </Sheet>
      <Sheet visible={!!hist} onClose={() => setHist(null)} title="Link history">
        {hist?.link_history?.slice().reverse().map((h: any, i: number) => (
          <View key={i}><T>{h.action}: {h.label}</T><T v="caption" numberOfLines={2}>{h.url}</T><T v="caption">{fmtDateTime(h.at)}{h.by ? ` · ${h.by}` : ""}</T></View>
        ))}
        <Section title="Stage history">
          {hist?.stage_history?.map((h: any, i: number) => <T key={i} v="caption">{fmtDateTime(h.at)} → {h.stage}</T>)}
        </Section>
      </Sheet>
    </>
  );
}
