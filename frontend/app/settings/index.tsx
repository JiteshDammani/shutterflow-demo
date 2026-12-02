import * as ImagePicker from "expo-image-picker";
import { Image } from "expo-image";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Switch, View } from "react-native";

import { mutate } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { radius, spacing, useTheme } from "@/src/theme";
import { Button, Card, Empty, Field, Icon, Loading, Screen, Section, SelectField, T } from "@/src/ui";

const LISTS: [string, string][] = [
  ["event_types", "Event types"], ["lead_statuses", "Client / lead statuses"], ["booking_statuses", "Booking statuses"],
  ["crew_roles", "Crew roles per event (candid, drone...)"], ["addon_services", "Quotation services (editing, album...)"], ["team_roles", "Team roles & specializations"], ["payment_modes", "Payment modes"], ["quote_statuses", "Quotation statuses"],
  ["deliverable_types", "Deliverable types"], ["deliverable_stages", "Deliverable / editing stages"], ["expense_categories", "Expense categories"],
  ["staff_emails", "Staff access (Google emails)"],
];
const OBJECTS: [string, string][] = [["services", "Services & rates"], ["packages", "Packages"], ["checklist_items", "Preparation checklist"]];
const TEXTS: [string, string][] = [
  ["quote_terms", "Quotation terms"], ["quote_notes", "Quotation notes"], ["templates.quotation", "Quotation message"],
  ["templates.booking_confirmation", "Booking confirmation"], ["templates.payment_receipt", "Payment receipt"], ["templates.payment_reminder", "Payment reminder"],
  ["templates.delivery", "Delivery message"], ["templates.team_assignment", "Team assignment message"],
];
const ID_FIELDS: [string, string, any?][] = [
  ["studio_name", "Studio name"], ["tagline", "Tagline"], ["phone", "Phone", "phone-pad"], ["whatsapp", "WhatsApp", "phone-pad"], ["email", "Email", "email-address"],
  ["website", "Website", "url"], ["address", "Address"], ["gst_or_tax_id", "Tax / GST number"],
];
const NUM_FIELDS: [string, string][] = [["daily_capacity", "Daily booking limit (all bookings per date)"], ["quote_validity_days", "Quotation validity (days)"], ["tax_percent", "Tax % on quotations"], ["assignment_buffer_minutes", "Team buffer between events (minutes)"]];
const REM_FIELDS: [string, string][] = [["event_days_before", "Upcoming event — days before"], ["missing_team_days_before", "Missing team — days before"], ["payment_due_days_before", "Client payment — days before event"], ["team_payment_after_days", "Team payment — days after event"], ["quote_followup_days", "Quotation follow-up — days after sent"], ["prep_days_before", "Preparation incomplete — days before"], ["delivery_deadline_days", "Delivery deadline — days after event"]];

export default function SettingsScreenGuard() {
  const owner = useIsOwner();
  if (!owner) return <Screen title="Not available"><Empty icon="lock-closed-outline" title="Owner only" subtitle="Ask the studio owner for this information." testID="owner-only-view" /></Screen>;
  return <SettingsScreen />;
}

function SettingsScreen() {
  const { data: s } = useSettings();
  const router = useRouter();
  const { colors } = useTheme();
  const { toast } = useFeedback();
  const [v, setV] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (s && !v) setV(JSON.parse(JSON.stringify(s))); }, [s, v]);
  if (!v) return <Screen title="Settings"><Loading /></Screen>;
  const set = (k: string, x: any) => setV({ ...v, [k]: x });
  const setRem = (k: string, x: any) => setV({ ...v, reminders: { ...v.reminders, [k]: x } });

  const save = async () => {
    const body: any = {};
    for (const k of ["studio_name", "tagline", "logo", "phone", "whatsapp", "email", "website", "address", "gst_or_tax_id", "currency_code", "currency_symbol", "number_locale", "default_country_code", "timezone", "tax_label",
      "quote_prefix", "capacity_statuses", "default_booking_status", "inactive_booking_statuses", "quote_draft_status", "quote_sent_status", "quote_accepted_status", "deliverable_final_stage",
      "allow_custom_items", "allow_overpayment", "allow_team_overpayment"]) body[k] = v[k];
    for (const [k] of NUM_FIELDS) { const n = Number(v[k]); if (String(v[k]).trim() === "" || isNaN(n)) return toast(`Enter a number for ${k.replace(/_/g, " ")}`, "error"); body[k] = n; }
    const rates: Record<string, number> = {};
    for (const r of v.crew_roles ?? []) {
      const n = Number(v.crew_rates?.[r] ?? 0);
      if (isNaN(n) || n < 0) return toast(`Enter a rate for ${r}`, "error");
      rates[r] = n;
    }
    body.crew_rates = rates;
    const rem: any = { ...v.reminders };
    for (const [k] of REM_FIELDS) { const n = Number(rem[k]); if (isNaN(n) || n < 0) return toast("Reminder days must be 0 or more", "error"); rem[k] = n; }
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(rem.notify_time)) return toast("Reminder time must be HH:MM (24h)", "error");
    body.reminders = rem;
    setSaving(true);
    try { const out = await mutate("/settings", "PUT", body); setV(JSON.parse(JSON.stringify(out))); toast("Settings saved"); }
    catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  const pickLogo = async () => {
    try {
      const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], allowsEditing: true, aspect: [1, 1], quality: 0.4, base64: true });
      if (r.canceled || !r.assets[0]?.base64) return;
      const a = r.assets[0];
      const uri = `data:${a.mimeType ?? "image/jpeg"};base64,${a.base64}`;
      if (uri.length > 400_000) return toast("Image too large — pick a smaller/cropped logo", "error");
      set("logo", uri);
    } catch { toast("Could not open the photo picker", "error"); }
  };
  const toggle = (k: string, label: string) => (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 48, gap: spacing.md }}>
      <T style={{ flex: 1 }}>{label}</T>
      <Switch testID={`settings-${k}-switch`} value={!!v[k]} onValueChange={(x) => set(k, x)} trackColor={{ true: colors.accent, false: colors.borderStrong }} thumbColor={colors.surfaceSecondary} />
    </View>
  );
  const nav = (items: [string, string][], path: string) => (
    <Card style={{ padding: 0 }}>
      {items.map(([k, label], i) => (
        <Pressable key={k} testID={`settings-open-${k}`} onPress={() => router.push({ pathname: path as any, params: { key: k, title: label } })}
          style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", minHeight: 52, paddingHorizontal: spacing.lg, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider }, pressed && { backgroundColor: colors.surfaceTertiary }]}>
          <T style={{ flex: 1 }}>{label}</T>
          <Icon name="chevron-forward" size={18} color={colors.muted} />
        </Pressable>
      ))}
    </Card>
  );
  return (
    <Screen title="Settings" testID="settings-screen" footer={<Button style={{ flex: 1 }} title="Save settings" loading={saving} onPress={save} testID="settings-save-button" />}>
      <T v="caption">Lists, templates and checklist open in their own editor and save immediately. Fields on this page save with the button below.</T>
      <Section title="Studio identity">
        <View style={{ flexDirection: "row", gap: spacing.md, alignItems: "center" }}>
          <Image source={v.logo ? { uri: v.logo } : require("../../assets/images/logo.png")} style={{ width: 64, height: 64, borderRadius: radius.md }} />
          <Button small variant="secondary" title="Change logo" icon="image-outline" onPress={pickLogo} testID="settings-logo-button" />
          {v.logo ? <Button small variant="ghost" title="Reset" onPress={() => set("logo", "")} testID="settings-logo-reset" /> : null}
        </View>
        {ID_FIELDS.map(([k, label, kb]) => <Field key={k} label={label} value={v[k] ?? ""} onChangeText={(x) => set(k, x)} keyboardType={kb} multiline={k === "address"} testID={`settings-${k}-input`} />)}
      </Section>
      <Section title="Currency & region">
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          <View style={{ flex: 1 }}><Field label="Currency code" value={v.currency_code} onChangeText={(x) => set("currency_code", x)} autoCapitalize="none" testID="settings-currency_code-input" /></View>
          <View style={{ flex: 1 }}><Field label="Symbol" value={v.currency_symbol} onChangeText={(x) => set("currency_symbol", x)} testID="settings-currency_symbol-input" /></View>
        </View>
        <SelectField label="Number format" value={v.number_locale} options={[{ label: "1,00,000 (Indian)", value: "en-IN" }, { label: "100,000 (International)", value: "en-US" }, { label: "100.000 (European)", value: "de-DE" }]} onChange={(x) => set("number_locale", x)} testID="settings-locale-select" />
        <Field label="Default country code for WhatsApp" value={v.default_country_code} onChangeText={(x) => set("default_country_code", x)} keyboardType="numeric" testID="settings-country-code-input" />
        <Field label="Tax label" value={v.tax_label} onChangeText={(x) => set("tax_label", x)} testID="settings-tax-label-input" />
      </Section>
      <Section title="Booking & capacity rules">
        {NUM_FIELDS.map(([k, label]) => <Field key={k} label={label} value={String(v[k])} onChangeText={(x) => set(k, x)} keyboardType="decimal-pad" testID={`settings-${k}-input`} />)}
        <SelectField multi label="Statuses that count toward the daily limit" value={v.capacity_statuses} options={v.booking_statuses} onChange={(x) => set("capacity_statuses", x)} testID="settings-capacity-statuses" />
        <SelectField label="Default status for new bookings" value={v.default_booking_status} options={v.booking_statuses} onChange={(x) => set("default_booking_status", x)} testID="settings-default-status" />
        <SelectField multi label="Inactive statuses (release team & excluded from totals)" value={v.inactive_booking_statuses} options={v.booking_statuses} onChange={(x) => set("inactive_booking_statuses", x)} testID="settings-inactive-statuses" />
      </Section>
      <Section title="Crew rates (for the tentative amount)" testID="settings-crew-rates">
        <T v="caption">A quotation shows an estimate: crew count × the rate of each role. The final amount is always typed by you.</T>
        {(v.crew_roles ?? []).map((r: string) => (
          <Field key={r} label={r} value={String(v.crew_rates?.[r] ?? "")} onChangeText={(x) => set("crew_rates", { ...v.crew_rates, [r]: x })} keyboardType="decimal-pad" testID={`settings-crew-rate-${r}`} />
        ))}
      </Section>
      <Section title="Quotations">
        <Field label="Number prefix" value={v.quote_prefix} onChangeText={(x) => set("quote_prefix", x)} autoCapitalize="none" testID="settings-quote_prefix-input" hint={`Next looks like ${v.quote_prefix}-${new Date().getFullYear()}-0001`} />
        <SelectField label="Draft status" value={v.quote_draft_status} options={v.quote_statuses} onChange={(x) => set("quote_draft_status", x)} testID="settings-quote-draft" />
        <SelectField label="Sent status" value={v.quote_sent_status} options={v.quote_statuses} onChange={(x) => set("quote_sent_status", x)} testID="settings-quote-sent" />
        <SelectField label="Accepted status (allows conversion)" value={v.quote_accepted_status} options={v.quote_statuses} onChange={(x) => set("quote_accepted_status", x)} testID="settings-quote-accepted" />
        {toggle("allow_custom_items", "Allow custom (free-text) items")}
      </Section>
      <Section title="Payments & delivery">
        {toggle("allow_overpayment", "Allow client overpayment beyond total")}
        {toggle("allow_team_overpayment", "Allow paying team beyond agreed rate")}
        <SelectField label="Final delivery stage" value={v.deliverable_final_stage} options={v.deliverable_stages} onChange={(x) => set("deliverable_final_stage", x)} testID="settings-final-stage" />
      </Section>
      <Section title="Reminders">
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 48 }}>
          <T>Reminders enabled</T>
          <Switch testID="settings-reminders-switch" value={!!v.reminders.enabled} onValueChange={(x) => setRem("enabled", x)} trackColor={{ true: colors.accent, false: colors.borderStrong }} thumbColor={colors.surfaceSecondary} />
        </View>
        <Field label="Notification time (HH:MM)" value={v.reminders.notify_time} onChangeText={(x) => setRem("notify_time", x)} testID="settings-notify-time-input" />
        {REM_FIELDS.map(([k, label]) => <Field key={k} label={label} value={String(v.reminders[k])} onChangeText={(x) => setRem(k, x)} keyboardType="numeric" testID={`settings-rem-${k}-input`} />)}
      </Section>
      <Section title="Lists">{nav(LISTS, "/settings/list")}</Section>
      <Section title="Services, packages, checklist">{nav(OBJECTS, "/settings/objects")}</Section>
      <Section title="Terms & message templates">{nav(TEXTS, "/settings/text")}</Section>
    </Screen>
  );
}
