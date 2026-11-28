import { View } from "react-native";

import { spacing } from "@/src/theme";
import { DateField, Field, SelectField, TimeField } from "@/src/ui";

export const emptyClient = { name: "", phone: "", alt_phone: "", email: "", event_type: "", event_date: "", start_time: "", end_time: "", venue: "", requirements: "", notes: "", status: "" };

export function ClientFields({ v, set, settings, compact }: { v: typeof emptyClient; set: (k: keyof typeof emptyClient, val: string) => void; settings: any; compact?: boolean }) {
  return (
    <>
      <Field label="Client name *" value={v.name} onChangeText={(t) => set("name", t)} testID="client-name-input" autoCapitalize="words" />
      <Field label="WhatsApp / mobile *" value={v.phone} onChangeText={(t) => set("phone", t)} keyboardType="phone-pad" testID="client-phone-input" hint="10-digit numbers get the default country code from Settings" />
      <Field label="Alternate number" value={v.alt_phone} onChangeText={(t) => set("alt_phone", t)} keyboardType="phone-pad" testID="client-alt-phone-input" />
      {!compact && (
        <>
          <Field label="Email" value={v.email} onChangeText={(t) => set("email", t)} keyboardType="email-address" testID="client-email-input" />
          <SelectField label="Event type" value={v.event_type} options={settings?.event_types ?? []} onChange={(x) => set("event_type", x)} testID="client-event-type-select" />
          <DateField label="Event date" value={v.event_date} onChange={(x) => set("event_date", x)} testID="client-event-date" optional />
          <View style={{ flexDirection: "row", gap: spacing.sm }}>
            <TimeField label="Start" value={v.start_time} onChange={(x) => set("start_time", x)} testID="client-start-time" />
            <TimeField label="End" value={v.end_time} onChange={(x) => set("end_time", x)} testID="client-end-time" />
          </View>
          <Field label="Venue / location" value={v.venue} onChangeText={(t) => set("venue", t)} testID="client-venue-input" />
          <Field label="Requirements" value={v.requirements} onChangeText={(t) => set("requirements", t)} multiline testID="client-requirements-input" />
          <Field label="Notes" value={v.notes} onChangeText={(t) => set("notes", t)} multiline testID="client-notes-input" />
          <SelectField label="Lead status" value={v.status} options={settings?.lead_statuses ?? []} onChange={(x) => set("status", x)} testID="client-status-select" />
        </>
      )}
    </>
  );
}

