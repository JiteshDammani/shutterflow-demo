import React from "react";
import { View } from "react-native";

import { fmtDate, fmtTime } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Card, DateField, Field, IconButton, Row, SelectField, T, TimeField } from "@/src/ui";

export type RoleRecord = Record<string, number>;
export const rolesToRecord = (list: any[] | null | undefined): RoleRecord => Object.fromEntries((list ?? []).map((r: any) => [r.role, Number(r.count) || 0]));
export const recordToRoles = (rec: RoleRecord) => Object.entries(rec).filter(([, count]) => count > 0).map(([role, count]) => ({ role, count }));
export const crewTotal = (rec: RoleRecord) => Object.values(rec).reduce((a, b) => a + b, 0);

/** Value of the "Other" choice in the sub-event list: the name is then typed by hand. */
export const OTHER = "__other__";

export type EventDraft = {
  key: string; // local list key
  id?: string; // set once the event exists in the database
  event_type: string;
  sub_event: string;
  custom: boolean; // "Other": the event name is typed by hand
  event_date: string;
  start_time: string;
  end_time: string;
  venue: string;
  notes: string;
  crew: RoleRecord; // how many of each role the event needs (candid, traditional, cinematographer, videographer, drone ...)
};

let seq = 0;
const newKey = () => `ev${Date.now()}_${seq++}`;

/** A new, empty event. It starts from the previous event's type, date and venue, because most events of a client share them. */
export const blankEvent = (prev?: EventDraft, defaultType = ""): EventDraft => ({
  key: newKey(), event_type: prev?.event_type || defaultType, sub_event: "", custom: false,
  event_date: prev?.event_date ?? "", start_time: "", end_time: "", venue: prev?.venue ?? "", notes: "", crew: {},
});

export const fromServer = (e: any, subEvents: Record<string, string[]>): EventDraft => {
  const list = subEvents?.[e.event_type] ?? [];
  return {
    key: String(e.id), id: e.id, event_type: e.event_type ?? "", sub_event: e.sub_event ?? "", custom: !!e.sub_event && !list.includes(e.sub_event),
    event_date: e.event_date ?? "", start_time: e.start_time ?? "", end_time: e.end_time ?? "", venue: e.venue ?? "", notes: e.notes ?? "",
    crew: rolesToRecord(e.roles),
  };
};

/** Body sent to the API: the crew goes as `roles`; the server adds them up. */
export const toPayload = (d: EventDraft) => ({
  ...(d.id ? { id: d.id } : {}),
  event_type: d.event_type, sub_event: d.sub_event.trim(), event_date: d.event_date, start_time: d.start_time, end_time: d.end_time,
  venue: d.venue.trim(), notes: d.notes.trim(), roles: recordToRoles(d.crew), photographers_needed: crewTotal(d.crew),
});

/** Returns a message for the first problem, or null when the event is complete. */
export function validateEvent(d: EventDraft, i: number): string | null {
  const name = d.sub_event.trim() || `Event ${i + 1}`;
  if (!d.event_type) return `${name}: choose the event type`;
  if (!d.sub_event.trim() && !d.id) return `Event ${i + 1}: choose the event, or type its name under Other`; // events from before sub-events may stay unnamed
  if (!d.event_date) return `${name}: choose the date`;
  if (!d.start_time || !d.end_time) return `${name}: set the start and end time`;
  if (d.end_time <= d.start_time) return `${name}: end time must be after start time`;
  return null;
}

export function EventCard({ ev, index, onChange, onRemove, subEvents, eventTypes, crewRoles, children }: {
  ev: EventDraft; index: number; onChange: (e: EventDraft) => void; onRemove: () => void; subEvents: Record<string, string[]>; eventTypes: string[];
  crewRoles: string[]; children?: React.ReactNode; // children: extra content at the bottom of the card
}) {
  const { colors } = useTheme();
  const set = (patch: Partial<EventDraft>) => onChange({ ...ev, ...patch });
  const list = subEvents[ev.event_type] ?? [];
  const t = `event-${index}`;
  return (
    <Card testID={`event-card-${index}`}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
        <View style={{ flex: 1 }}><T v="h3" numberOfLines={1}>{`Event ${index + 1}${ev.sub_event ? ` · ${ev.sub_event}` : ""}`}</T></View>
        <IconButton name="trash-outline" color={colors.error} testID={`${t}-remove`} onPress={onRemove} />
      </View>
      <SelectField label="Event type *" value={ev.event_type} options={eventTypes} testID={`${t}-type`}
        onChange={(v: string) => set({ event_type: v, ...(ev.custom ? {} : { sub_event: "" }) })} />
      <SelectField label="Event *" value={ev.custom ? OTHER : ev.sub_event} testID={`${t}-sub`}
        placeholder={ev.event_type ? "Choose the event" : "Choose the event type first"}
        options={[...list, { label: "Other (type the name)", value: OTHER }]}
        onChange={(v: string) => (v === OTHER ? set({ custom: true, sub_event: "" }) : set({ custom: false, sub_event: v }))} />
      {ev.custom && (
        <Field label="Event name *" value={ev.sub_event} onChangeText={(x) => set({ sub_event: x })} placeholder="e.g. Ring ceremony, Griha Pravesh"
          autoCapitalize="words" testID={`${t}-name`} />
      )}
      <DateField label="Date *" value={ev.event_date} onChange={(v) => set({ event_date: v })} testID={`${t}-date`} />
      <View style={{ flexDirection: "row", gap: spacing.sm }}>
        <TimeField label="Start *" value={ev.start_time} onChange={(v) => set({ start_time: v })} testID={`${t}-start`} />
        <TimeField label="End *" value={ev.end_time} onChange={(v) => set({ end_time: v })} testID={`${t}-end`} />
      </View>
      <Field label="Venue" value={ev.venue} onChangeText={(x) => set({ venue: x })} testID={`${t}-venue`} />
      <CrewCounters roles={crewRoles} value={ev.crew} onChange={(crew) => set({ crew })} testID={`${t}-crew`} />
      <Field label="Notes" value={ev.notes} onChangeText={(x) => set({ notes: x })} testID={`${t}-notes`} />
      {children}
    </Card>
  );
}

/** Read-only view of a stored event (client screen, and later quotation and booking). */
export function EventSummaryCard({ e, index = 0, footer, hideCrew }: { e: any; index?: number; footer?: React.ReactNode; hideCrew?: boolean }) {
  const label = e.sub_event || e.event_type || "Event";
  const crew: { role: string; count: number }[] = e.roles ?? [];
  return (
    <Card index={index} testID={`event-summary-${e.id}`}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm }}>
        <View style={{ flex: 1 }}><T v="h3" numberOfLines={1}>{label}</T></View>
        {e.booking_id ? <Badge text="Booked" /> : null}
      </View>
      {e.sub_event && e.event_type ? <T v="caption">{e.event_type}</T> : null}
      <Row label="Date" value={fmtDate(e.event_date, true)} />
      {e.start_time ? <Row label="Time" value={`${fmtTime(e.start_time)} – ${fmtTime(e.end_time)}`} /> : null}
      {e.venue ? <Row label="Venue" value={e.venue} /> : null}
      {hideCrew ? null : crew.length ? (
        <View style={{ gap: 2 }}>
          <T v="label">{`Crew (${e.photographers_needed ?? crewTotal(rolesToRecord(crew))})`}</T>
          {crew.map((r) => <T key={r.role} v="caption">{`${r.count} × ${r.role}`}</T>)}
        </View>
      ) : <Row label="Crew" value={e.photographers_needed ? String(e.photographers_needed) : "—"} />}
      {e.notes ? <T v="caption">{e.notes}</T> : null}
      {footer}
    </Card>
  );
}

// ------------------------------------------------------------------ crew of one event: a counter for every role
export function CrewCounters({ roles, value, onChange, testID }: { roles: string[]; value: RoleRecord; onChange: (v: RoleRecord) => void; testID: string }) {
  const names = [...roles, ...Object.keys(value).filter((k) => !roles.includes(k))];
  const bump = (role: string, d: number) => onChange({ ...value, [role]: Math.max(0, Math.min(50, (value[role] ?? 0) + d)) });
  return (
    <View style={{ gap: spacing.xs }} testID={testID}>
      <T v="label">Crew needed for this event</T>
      {names.map((r) => (
        <View key={r} style={{ flexDirection: "row", alignItems: "center" }}>
          <View style={{ flex: 1 }}><T>{r}</T></View>
          <IconButton name="remove-circle-outline" testID={`${testID}-${r}-minus`} onPress={() => bump(r, -1)} />
          <T v="h3" style={{ minWidth: 28, textAlign: "center" }}>{String(value[r] ?? 0)}</T>
          <IconButton name="add-circle-outline" testID={`${testID}-${r}-plus`} onPress={() => bump(r, 1)} />
        </View>
      ))}
      <T v="caption">{`Crew total: ${crewTotal(value)}`}</T>
    </View>
  );
}
