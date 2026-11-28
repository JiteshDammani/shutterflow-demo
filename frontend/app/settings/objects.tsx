import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";

import { mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, Field, IconButton, Loading, Screen, T } from "@/src/ui";

const SCHEMAS: Record<string, { key: string; label: string; num?: boolean }[]> = {
  services: [{ key: "name", label: "Service name" }, { key: "rate", label: "Default rate", num: true }],
  packages: [{ key: "name", label: "Package name" }, { key: "price", label: "Price", num: true }, { key: "description", label: "Includes" }],
  checklist_items: [{ key: "category", label: "Category" }, { key: "item", label: "Checklist item" }],
};

/** Editor for structured settings lists. Changes apply to new quotations/bookings. */
export default function ObjectsEditor() {
  const { key, title } = useLocalSearchParams<{ key: string; title: string }>();
  const schema = SCHEMAS[key];
  const router = useRouter();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast } = useFeedback();
  const [rows, setRows] = useState<Record<string, string>[] | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (s && !rows) setRows((s[key] ?? []).map((r: any) => Object.fromEntries(schema.map((f) => [f.key, String(r[f.key] ?? "")]))));
  }, [s, key, rows, schema]);
  if (!rows) return <Screen title={title ?? key}><Loading /></Screen>;
  const save = async () => {
    const out: any[] = [];
    for (const r of rows) {
      if (!r[schema[0].key]?.trim() && !r[schema[schema.length - 1].key]?.trim()) continue;
      const o: any = {};
      for (const f of schema) {
        if (f.num) { const n = Number(r[f.key] || 0); if (isNaN(n) || n < 0) return toast(`${f.label} must be a number ≥ 0`, "error"); o[f.key] = n; }
        else o[f.key] = r[f.key].trim();
      }
      if (!o[schema[key === "checklist_items" ? 1 : 0].key]) return toast(`Every row needs a ${schema[key === "checklist_items" ? 1 : 0].label.toLowerCase()}`, "error");
      out.push(o);
    }
    setSaving(true);
    try { await mutate("/settings", "PUT", { [key]: out }); toast("Saved"); router.back(); }
    catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  return (
    <Screen title={title ?? key} testID="settings-objects-screen" footer={<Button style={{ flex: 1 }} title="Save" loading={saving} onPress={save} testID="settings-objects-save-button" />}>
      <T v="caption">{key === "checklist_items" ? "Copied into each new booking; existing bookings keep their own checklist." : "Used when building quotations. Rates can still be edited per quotation."}</T>
      {rows.map((r, i) => (
        <Card key={i}>
          <View style={{ flexDirection: "row", justifyContent: "flex-end", marginBottom: -spacing.sm }}>
            <IconButton name="trash-outline" color={colors.error} onPress={() => setRows(rows.filter((_, n) => n !== i))} testID={`settings-object-remove-${i}`} />
          </View>
          {schema.map((f) => (
            <Field key={f.key} label={f.label} value={r[f.key]} onChangeText={(t) => setRows(rows.map((x, n) => (n === i ? { ...x, [f.key]: t } : x)))} keyboardType={f.num ? "decimal-pad" : "default"} testID={`settings-object-${i}-${f.key}`} />
          ))}
        </Card>
      ))}
      <Button variant="secondary" icon="add" title="Add row" onPress={() => setRows([...rows, Object.fromEntries(schema.map((f) => [f.key, ""]))])} testID="settings-object-add-button" />
    </Screen>
  );
}
