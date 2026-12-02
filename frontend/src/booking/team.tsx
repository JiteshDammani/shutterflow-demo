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

/** Team of a booking, event by event: who is needed (with the candid / traditional split), who is assigned, and one message per person. */
export function TeamTab({ data }: { data: any }) {
  const b = data.booking;
  const events: any[] = b.events ?? [];
  const owner = useIsOwner();
  const money = useMoney();
  const { colors } = useTheme();
  const { toast, confirm, message } = useFeedback();
  const { data: s } = useSettings();
  const [target, setTarget] = useState<{ event: any; role?: string } | null>(null); // event (and role slot) being filled
  const [form, setForm] = useState<any>(null);
  const [payFor, setPayFor] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const avail = useQuery<any[]>({
    queryKey: ["availability", b.id, target?.event.id],
    queryFn: () => api(`/bookings/${b.id}/availability?event_id=${target!.event.id}`),
    enabled: !!target && owner,
  });
  const all: any[] = data.assignments ?? [];
  const forEvent = (e: any) => all.filter((a) => a.event_id === e.id);

  const choose = (row: any) => {
    const m = row.member;
    const slot = target?.role;
    const roles: string[] = [...new Set([...(slot ? [slot] : []), ...(m.roles ?? [])])];
    const role = slot ?? roles[0] ?? "";
    setForm({ edit: false, event: target!.event, member: { ...m, roles }, role, rate: String(m.default_rates?.[role] ?? ""), reporting_time: "", instructions: "", notes: "" });
    setTarget(null);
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
        const a = await mutate(`/bookings/${b.id}/assignments`, "POST", { member_id: form.member.id, event_id: form.event.id, role: form.role, rate, reporting_time: form.reporting_time, instructions: form.instructions, notes: form.notes });
        setForm(null);
        if (await confirm({ title: `${a.member_name} assigned`, message: "Prepare the WhatsApp message with their event timings and role now?", confirmText: "Prepare message", cancelText: "Later" }))
          message({ kind: "team_assignment", assignment_id: a.id, booking_id: b.id, recipient: a.member_name, title: `Message ${a.member_name}` });
      }
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };

  const people = [...new Map(all.map((a) => [a.member_id, a])).values()]; // one entry per person, whatever number of events they work

  const assignmentCard = (a: any) => (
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
          <Button small variant="secondary" icon="cash-outline" title="Pay" testID={`assignment-${a.id}-pay`} disabled={a.pending <= 0} onPress={() => setPayFor(a)} />
          <IconButton name="create-outline" testID={`assignment-${a.id}-edit`} onPress={() => setForm({ edit: true, id: a.id, member: { name: a.member_name, roles: [a.role] }, role: a.role, rate: String(a.rate), reporting_time: a.reporting_time, instructions: a.instructions ?? "", notes: a.notes ?? "" })} />
          <IconButton name="person-remove-outline" color={colors.error} testID={`assignment-${a.id}-remove`} onPress={async () => {
            if (await confirm({ title: `Remove ${a.member_name}?`, message: "They become available for this event's time again.", confirmText: "Remove", danger: true })) {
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
  );

  return (
    <>
      <T v="caption">Team is assigned event by event. A person cannot be assigned to two events whose times overlap.</T>
      {events.map((e, i) => {
        const mine = forEvent(e);
        const need: number = e.photographers_needed ?? 0;
        const slots: { role: string; count: number }[] = e.roles ?? [];
        const placed = mine.filter((a) => slots.some((r) => r.role === a.role)).length;
        return (
          <Section key={e.id} title={`${e.sub_event || e.event_type} · ${fmtDate(e.event_date)}`} testID={`team-event-${e.id}`}>
            <T v="caption">{fmtTime(e.start_time)}–{fmtTime(e.end_time)}{e.venue ? ` · ${e.venue}` : ""}</T>
            {need > 0 && (
              <Card>
                <T v="label">{`Crew needed: ${need}`}</T>
                {slots.length ? slots.map((r) => {
                  const got = mine.filter((a) => a.role === r.role).length;
                  return (
                    <View key={r.role} style={{ flexDirection: "row", alignItems: "center" }}>
                      <View style={{ flex: 1 }}><T color={got >= r.count ? colors.success : colors.warning}>{`${r.role}: ${got} of ${r.count}`}</T></View>
                      {owner && !b.is_inactive && got < r.count && <Button small variant="secondary" icon="add" title="Assign" testID={`team-${e.id}-slot-${r.role}`} onPress={() => setTarget({ event: e, role: r.role })} />}
                    </View>
                  );
                }) : <T v="caption" color={colors.warning}>No crew roles set for this event. Set them on the client or quotation, or assign anyone below.</T>}
                {slots.length > 0 && placed < need && <T v="caption">{`${need - placed} crew member${need - placed === 1 ? "" : "s"} still to assign`}</T>}
              </Card>
            )}
            {mine.length === 0 && <T v="caption" color={colors.error}>No team assigned to this event yet.</T>}
            {mine.map(assignmentCard)}
            {owner && !b.is_inactive && <Button variant="secondary" icon="person-add-outline" title="Assign team member" onPress={() => setTarget({ event: e })} testID={`assign-member-${e.id}`} />}
          </Section>
        );
      })}
      {owner && people.length > 0 && (
        <Section title="WhatsApp to the team" testID="team-messages">
          <T v="caption">One message per person, with every event they work, its timings and their role.</T>
          {people.map((a) => (
            <Card key={a.member_id}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
                <View style={{ flex: 1 }}>
                  <T v="h3">{a.member_name}</T>
                  <T v="caption">{all.filter((x) => x.member_id === a.member_id).length} event(s)</T>
                </View>
                <Button small icon="logo-whatsapp" title="Send schedule" testID={`team-message-${a.member_id}`}
                  onPress={() => message({ kind: "team_assignment", assignment_id: a.id, booking_id: b.id, recipient: a.member_name, title: `Message ${a.member_name}` })} />
              </View>
            </Card>
          ))}
        </Section>
      )}
      <Sheet visible={!!target} onClose={() => setTarget(null)} title={target ? `Team for ${target.event.sub_event || target.event.event_type}${target.role ? ` · ${target.role}` : ""}` : "Team"}>
        {avail.isLoading ? <Loading /> : (avail.data ?? []).length === 0 ? <T>No active team members. Add them under More → Team.</T> : [...(avail.data ?? [])]
          .sort((x, y) => Number(!!target?.role && y.member.roles.includes(target.role)) - Number(!!target?.role && x.member.roles.includes(target.role)))
          .map((row) => {
            const blocked = row.status === "conflict" || row.status === "assigned";
            return (
              <Pressable key={row.member.id} testID={`availability-${row.member.id}`} disabled={blocked} onPress={() => choose(row)}
                style={{ padding: spacing.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, opacity: blocked ? 0.6 : 1, gap: 2 }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <T v="h3">{row.member.name}</T>
                  <Badge text={statusLabel[row.status]} testID={`availability-${row.member.id}-status`} />
                </View>
                <T v="caption">{row.member.roles.join(", ")}</T>
                {row.conflicts.map((c: any, i: number) => <T key={i} v="caption" color={colors.error}>Busy: {c.client_name}{c.event_name ? ` - ${c.event_name}` : ""} {fmtTime(c.start_time)}–{fmtTime(c.end_time)} ({c.role})</T>)}
              </Pressable>
            );
          })}
      </Sheet>
      <Sheet visible={!!form} onClose={() => setForm(null)} title={form?.edit ? `Edit ${form?.member.name}` : `Assign ${form?.member.name ?? ""}`}>
        {form && (
          <>
            {!form.edit && <T v="caption">{`${form.event.sub_event || form.event.event_type} · ${fmtDate(form.event.event_date)} · ${fmtTime(form.event.start_time)}–${fmtTime(form.event.end_time)}`}</T>}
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
    </>
  );
}
