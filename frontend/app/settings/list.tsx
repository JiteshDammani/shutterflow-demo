import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";

import { mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, Field, IconButton, Loading, Screen, T } from "@/src/ui";

/** Editor for a plain text list in settings (event types, statuses, modes, roles, staff emails…). */
export default function ListEditor() {
  const { key, title } = useLocalSearchParams<{ key: string; title: string }>();
  const router = useRouter();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast, confirm } = useFeedback();
  const [list, setList] = useState<string[] | null>(null);
  const [add, setAdd] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (s && !list) setList([...(s[key] ?? [])]); }, [s, key, list]);
  if (!list) return <Screen title={title ?? "List"}><Loading /></Screen>;
  const move = (i: number, d: number) => { const l = [...list]; const j = i + d; if (j < 0 || j >= l.length) return; [l[i], l[j]] = [l[j], l[i]]; setList(l); };
  const save = async () => {
    setSaving(true);
    try { await mutate("/settings", "PUT", { [key]: list }); toast("Saved"); router.back(); }
    catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  const isEmail = key === "staff_emails";
  return (
    <Screen title={title ?? key} testID="settings-list-screen" footer={<Button style={{ flex: 1 }} title="Save list" loading={saving} onPress={save} testID="settings-list-save-button" />}>
      {isEmail ? <T v="caption">People who sign in with these Google emails get staff access (no quotations, payments, reports or settings). Remove an email to revoke access.</T>
        : <T v="caption">Renaming or removing a value does not change existing records that already use it.</T>}
      {list.map((x, i) => (
        <Card key={i} style={{ flexDirection: "row", alignItems: "center", paddingVertical: spacing.xs }}>
          <View style={{ flex: 1 }}><Field label={`#${i + 1}`} value={x} onChangeText={(t) => setList(list.map((y, n) => (n === i ? t : y)))} autoCapitalize={isEmail ? "none" : "sentences"} testID={`settings-list-item-${i}`} /></View>
          <IconButton name="arrow-up" onPress={() => move(i, -1)} testID={`settings-list-up-${i}`} />
          <IconButton name="trash-outline" color={colors.error} testID={`settings-list-remove-${i}`} onPress={async () => {
            if (await confirm({ title: "Remove value?", message: `"${x}" will no longer be offered for new records.`, confirmText: "Remove", danger: true })) setList(list.filter((_, n) => n !== i));
          }} />
        </Card>
      ))}
      <View style={{ flexDirection: "row", gap: spacing.sm, alignItems: "flex-end" }}>
        <View style={{ flex: 1 }}><Field label={isEmail ? "Add email" : "Add value"} value={add} onChangeText={setAdd} keyboardType={isEmail ? "email-address" : "default"} testID="settings-list-add-input" /></View>
        <Button title="Add" disabled={!add.trim()} testID="settings-list-add-button" onPress={() => {
          const val = add.trim();
          if (list.some((y) => y.toLowerCase() === val.toLowerCase())) return toast("Already in the list", "error");
          if (isEmail && !/^\S+@\S+\.\S+$/.test(val)) return toast("Enter a valid email", "error");
          setList([...list, val]); setAdd("");
        }} />
      </View>
    </Screen>
  );
}
