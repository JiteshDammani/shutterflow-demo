import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";

import { mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { Button, Field, Loading, Screen, T } from "@/src/ui";

const PLACEHOLDERS: Record<string, string> = {
  quotation: "{client_name} {studio_name} {studio_phone} {quote_number} {event_type} {event_date} {start_time} {end_time} {venue} {services} {total} {valid_until}",
  booking_confirmation: "{client_name} {studio_name} {event_type} {event_date} {start_time} {end_time} {venue} {services} {total} {received} {balance}",
  payment_receipt: "{client_name} {studio_name} {amount} {mode} {payment_date} {event_type} {event_date} {total} {received} {balance}",
  payment_reminder: "{client_name} {studio_name} {event_type} {event_date} {total} {received} {balance}",
  delivery: "{client_name} {studio_name} {event_type} {event_date} {links}",
  team_assignment: "{member_name} {role} {client_name} {event_type} {event_date} {reporting_time} {start_time} {end_time} {venue} {instructions} {studio_name}",
};

/** Edits quotation terms/notes and WhatsApp message templates. */
export default function TextEditor() {
  const { key, title } = useLocalSearchParams<{ key: string; title: string }>();
  const router = useRouter();
  const { data: s } = useSettings();
  const { toast } = useFeedback();
  const [text, setText] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const tpl = key.startsWith("templates.") ? key.split(".")[1] : null;
  useEffect(() => { if (s && text === null) setText(tpl ? s.templates[tpl] : s[key]); }, [s, key, tpl, text]);
  if (text === null) return <Screen title={title ?? key}><Loading /></Screen>;
  const save = async () => {
    if (tpl && !text.trim()) return toast("Template cannot be empty", "error");
    setSaving(true);
    try {
      await mutate("/settings", "PUT", tpl ? { templates: { ...s!.templates, [tpl]: text } } : { [key]: text });
      toast("Saved"); router.back();
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  return (
    <Screen title={title ?? key} testID="settings-text-screen" footer={<Button style={{ flex: 1 }} title="Save" loading={saving} onPress={save} testID="settings-text-save-button" />}>
      {tpl && <T v="caption">Placeholders replaced with real values: {PLACEHOLDERS[tpl]}</T>}
      <Field label={title ?? key} value={text} onChangeText={setText} multiline testID="settings-text-input" />
    </Screen>
  );
}
