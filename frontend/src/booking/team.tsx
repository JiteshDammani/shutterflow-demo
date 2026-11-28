import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, View } from "react-native";

import { api, mutate } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { PaymentSheet } from "@/src/booking/payment-sheet";
import { useFeedback } from "@/src/feedback";
import { fmtDate, fmtTime, useMoney, useSettings } from "@/src/hooks";
import { radius, spacing, useTheme } from "@/src/theme";
import { Badge, Button, Card, Field, IconButton, Loading, Row, Section, SelectField, Sheet, T, TimeField } from "@/src/ui";

const statusLabel: Record<string, string> = { available: "Available", conflict: "Conflict", booked_same_day: "Booked same day (no overlap)", assigned: "Assigned" };

export function TeamTab({ data }: { data: any }) {
  const b = data.booking;
  const owner = useIsOwner();
  const money = useMoney();
  const { colors } = useTheme();
  const { toast, confirm, message } = useFeedback();
  const { data: s } = useSettings();
  const [picker, setPicker] = useState(false);
  const [form, setForm] = useState<any>(null);
  const [payFor, setPayFor] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const avail = useQuery<any[]>({ queryKey: ["availability", b.id], queryFn: () => api(`/bookings/${b.id}/availability`), enabled: picker && owner });

  const choose = (row: any) => {
    const m = row.member;
    setPicker(false);
    const role = m.roles[0] ?? "";
    setForm({ edit: false, member: m, role, rate: String(m.default_rates?.[role] ?? ""), reporting_time: "", instructions: "", notes: "" });
  };
  const save = async () => {
    const rate = Number(form.rate || 0);
    if (isNaN(rate) || rate < 0) return toast("Rate must be 0 or more", "error");
    setSaving(true);
    try {
      if (form.edit) {
        await mutate(`/assignments/${form.id}`, "PUT", { role: form.role, rate, reporting_time: form.reporting_time, instructions: form.instructions, notes: form.notes });
        toast("Assignment updated");
        setForm(null);
      } else {
        const a = await mutate(`/bookings/${b.id}/assignments`, "POST", { member_id: form.member.id, role: form.role, rate, reporting_time: form.reporting_time, instructions: form.instructions, notes: form.notes });
        setForm(null);
        if (await confirm({ title: `${a.member_name} assigned`, message: "Prepare the individual WhatsApp assignment message now?", confirmText: "Prepare message", cancelText: "Later" }))
          message({ kind: "team_assignment", assignment_id: a.id, booking_id: b.id, recipient: a.member_name, title: `Message ${a.member_name}` });
      }
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };

  return (
    <>
      <T v="caption">{fmtDate(b.event_date, true)} · {fmtTime(b.start_time)}–{fmtTime(b.end_time)}. Overlapping assignments are blocked.</T>
      {data.assignments.length === 0 && <T v="caption" color={colors.error}>No team assigned yet.</T>}
      {data.assignments.map((a: any) => (
        <Card key={a.id} testID={`assignment-${a.id}`}>
          <View style={{ flexDirection: "row", alignItems: "center" }}>
            <View style={{ flex: 1 }}>
              <T v="h3">{a.member_name}</T>
              <T v="caption">{a.role}{a.reporting_time ? ` · reports ${fmtTime(a.reporting_time)}` : ""}</T>
            </View>
            {owner && <Badge text={a.payment_status} />}
          </View>
          {owner && <Row label="Agreed rate · paid · pending" value={`${money(a.rate)} · ${money(a.paid)} · ${money(a.pending)}`} testID={`assignment-${a.id}-money`} />}
          {a.instructions ? <T v="caption">Instructions: {a.instructions}</T> : null}
          {owner && (
            <View style={{ flexDirection: "row", gap: spacing.xs, flexWrap: "wrap", marginTop: spacing.xs }}>
              <Button small variant="secondary" icon="logo-whatsapp" title="Message" testID={`assignment-${a.id}-message`} onPress={() => message({ kind: "team_assignment", assignment_id: a.id, booking_id: b.id, recipient: a.member_name, title: `Message ${a.member_name}` })} />
              <Button small variant="secondary" icon="cash-outline" title="Pay" testID={`assignment-${a.id}-pay`} disabled={a.pending <= 0} onPress={() => setPayFor(a)} />
              <IconButton name="create-outline" testID={`assignment-${a.id}-edit`} onPress={() => setForm({ edit: true, id: a.id, member: { name: a.member_name, roles: [a.role] }, role: a.role, rate: String(a.rate), reporting_time: a.reporting_time, instructions: a.instructions ?? "", notes: a.notes ?? "" })} />
              <IconButton name="person-remove-outline" color={colors.error} testID={`assignment-${a.id}-remove`} onPress={async () => {
                if (await confirm({ title: `Remove ${a.member_name}?`, message: "They become available for this time slot again.", confirmText: "Remove", danger: true })) {
                  try { await mutate(`/assignments/${a.id}`, "DELETE"); toast("Removed"); } catch (e: any) { toast(e.message, "error"); }
                }
              }} />
            </View>
          )}
          {owner && a.payments?.length > 0 && (
            <View style={{ marginTop: spacing.xs }}>
              {a.payments.map((p: any) => (
                <View key={p.id} style={{ flexDirection: "row", alignItems: "center" }}>
                  <T v="caption" style={{ flex: 1 }}>{fmtDate(p.date)} · {p.mode} · {money(p.amount)}{p.voided ? ` (voided: ${p.void_reason})` : ""}</T>
                  {!p.voided && <Pressable testID={`team-payment-${p.id}-void`} onPress={async () => {
                    const r = await confirm({ title: "Void team payment?", message: "It stays in history but no longer counts as paid.", confirmText: "Void", danger: true });
                    if (r) { try { await mutate(`/team-payments/${p.id}/void`, "POST", { reason: "Voided by owner" }); toast("Voided"); } catch (e: any) { toast(e.message, "error"); } }
                  }}><T v="caption" color={colors.error}>Void</T></Pressable>}
                </View>
              ))}
            </View>
          )}
        </Card>
      ))}
      {owner && !b.is_inactive && <Button icon="person-add-outline" title="Assign team member" onPress={() => setPicker(true)} testID="assign-member-button" />}
      <Sheet visible={picker} onClose={() => setPicker(false)} title="Team availability">
        {avail.isLoading ? <Loading /> : (avail.data ?? []).length === 0 ? <T>No active team members. Add them under More → Team.</T> : (avail.data ?? []).map((row) => {
          const blocked = row.status === "conflict" || row.status === "assigned";
          return (
            <Pressable key={row.member.id} testID={`availability-${row.member.id}`} disabled={blocked} onPress={() => choose(row)}
              style={{ padding: spacing.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, opacity: blocked ? 0.6 : 1, gap: 2 }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <T v="h3">{row.member.name}</T>
                <Badge text={statusLabel[row.status]} testID={`availability-${row.member.id}-status`} />
              </View>
              <T v="caption">{row.member.roles.join(", ")}</T>
              {row.conflicts.map((c: any, i: number) => <T key={i} v="caption" color={colors.error}>Busy: {c.client_name} {fmtTime(c.start_time)}–{fmtTime(c.end_time)} ({c.role})</T>)}
            </Pressable>
          );
        })}
      </Sheet>
      <Sheet visible={!!form} onClose={() => setForm(null)} title={form?.edit ? `Edit ${form?.member.name}` : `Assign ${form?.member.name ?? ""}`}>
        {form && (
          <>
            <SelectField label="Role *" value={form.role} options={form.edit ? (s?.team_roles ?? [form.role]) : form.member.roles}
              onChange={(r) => setForm({ ...form, role: r, rate: form.edit ? form.rate : String(form.member.default_rates?.[r] ?? form.rate) })} testID="assign-role-select" />
            <Field label="Agreed rate for this event" value={form.rate} onChangeText={(t) => setForm({ ...form, rate: t })} keyboardType="decimal-pad" testID="assign-rate-input" hint="Defaults to the member's rate for the role; edit freely." />
            <TimeField label="Reporting time (optional)" value={form.reporting_time} onChange={(t) => setForm({ ...form, reporting_time: t })} testID="assign-reporting-time" />
            <Field label="Special instructions" value={form.instructions} onChangeText={(t) => setForm({ ...form, instructions: t })} multiline testID="assign-instructions-input" />
            <Field label="Internal notes" value={form.notes} onChangeText={(t) => setForm({ ...form, notes: t })} testID="assign-notes-input" />
            <Button title={form.edit ? "Save" : "Assign"} loading={saving} onPress={save} testID="assign-save-button" />
          </>
        )}
      </Sheet>
      {payFor && <PaymentSheet visible onClose={() => setPayFor(null)} path={`/assignments/${payFor.id}/payments`} title={`Pay ${payFor.member_name}`} balanceLabel={money(payFor.pending)} />}
      {owner && data.assignments.length > 1 && <Section title="Tip"><T v="caption">Each member gets an individual message — tap Message on each card.</T></Section>}
    </>
  );
}

