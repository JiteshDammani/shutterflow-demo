import { Field, SelectField } from "@/src/ui";

export const emptyClient = { name: "", phone: "", alt_phone: "", email: "", event_type: "", event_date: "", start_time: "", end_time: "", venue: "", requirements: "", notes: "", status: "" };

/**
 * Client form fields. Events (type, date, time, venue, photographers) are no longer part of the client's own fields: they are
 * edited with the event cards (see event-editor.tsx). `part` lets a screen put the events between contact details and the rest.
 */
export function ClientFields({ v, set, settings, compact, part = "all" }: {
  v: typeof emptyClient; set: (k: keyof typeof emptyClient, val: string) => void; settings: any; compact?: boolean; part?: "all" | "contact" | "details";
}) {
  const contact = part !== "details";
  const details = !compact && part !== "contact";
  return (
    <>
      {contact && (
        <>
          <Field label="Client name *" value={v.name} onChangeText={(t) => set("name", t)} testID="client-name-input" autoCapitalize="words" />
          <Field label="WhatsApp / mobile *" value={v.phone} onChangeText={(t) => set("phone", t)} keyboardType="phone-pad" testID="client-phone-input" hint="10-digit numbers get the default country code from Settings" />
          <Field label="Alternate number" value={v.alt_phone} onChangeText={(t) => set("alt_phone", t)} keyboardType="phone-pad" testID="client-alt-phone-input" />
          {!compact && <Field label="Email" value={v.email} onChangeText={(t) => set("email", t)} keyboardType="email-address" testID="client-email-input" />}
        </>
      )}
      {details && (
        <>
          <Field label="Requirements" value={v.requirements} onChangeText={(t) => set("requirements", t)} multiline testID="client-requirements-input" />
          <Field label="Notes" value={v.notes} onChangeText={(t) => set("notes", t)} multiline testID="client-notes-input" />
          <SelectField label="Lead status" value={v.status} options={settings?.lead_statuses ?? []} onChange={(x) => set("status", x)} testID="client-status-select" />
        </>
      )}
    </>
  );
}
