import { useEffect, useMemo, useState } from "react";
import { Pressable, View } from "react-native";

import { mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, Field, Icon, IconButton, Progress, T } from "@/src/ui";

export function PrepTab({ booking }: { booking: any }) {
  const { colors } = useTheme();
  const { toast } = useFeedback();
  const [list, setList] = useState<any[]>(booking.checklist ?? []);
  const [notes, setNotes] = useState(booking.prep_notes ?? "");
  const [newItem, setNewItem] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => { setList(booking.checklist ?? []); setNotes(booking.prep_notes ?? ""); setDirty(false); }, [booking]);
  const groups = useMemo(() => {
    const g: Record<string, any[]> = {};
    list.forEach((c) => (g[c.category || "General"] ||= []).push(c));
    return g;
  }, [list]);
  const done = list.filter((c) => c.done).length;
  const update = (l: any[]) => { setList(l); setDirty(true); };
  const save = async () => {
    setSaving(true);
    try { await mutate(`/bookings/${booking.id}/checklist`, "PUT", { checklist: list, prep_notes: notes }); toast("Preparation saved"); setDirty(false); }
    catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  return (
    <>
      <Card>
        <T v="h3" testID="prep-progress-text">{done}/{list.length} complete{list.length && done === list.length ? " ✓" : ""}</T>
        <Progress value={done} total={list.length} />
      </Card>
      {Object.entries(groups).map(([cat, items]) => (
        <View key={cat} style={{ gap: spacing.xs }}>
          <T v="label">{cat}</T>
          {items.map((c) => (
            <View key={c.id} style={{ flexDirection: "row", alignItems: "center" }}>
              <Pressable testID={`prep-item-${c.id}`} onPress={() => update(list.map((x) => (x.id === c.id ? { ...x, done: !x.done } : x)))} style={{ flex: 1, flexDirection: "row", gap: spacing.sm, alignItems: "center", minHeight: 44 }}>
                <Icon name={c.done ? "checkbox" : "square-outline"} color={c.done ? colors.success : colors.muted} />
                <T style={c.done ? { textDecorationLine: "line-through", color: colors.muted } : undefined}>{c.item}</T>
              </Pressable>
              <IconButton name="close" color={colors.muted} testID={`prep-item-${c.id}-remove`} onPress={() => update(list.filter((x) => x.id !== c.id))} />
            </View>
          ))}
        </View>
      ))}
      <View style={{ flexDirection: "row", gap: spacing.sm, alignItems: "flex-end" }}>
        <View style={{ flex: 1 }}><Field label="Add item for this event" value={newItem} onChangeText={setNewItem} testID="prep-new-item-input" /></View>
        <Button title="Add" disabled={!newItem.trim()} testID="prep-add-item-button" onPress={() => { update([...list, { id: `new-${Date.now()}`, category: "Event specific", item: newItem.trim(), done: false }]); setNewItem(""); }} />
      </View>
      <Field label="Event notes / special instructions" value={notes} onChangeText={(t) => { setNotes(t); setDirty(true); }} multiline testID="prep-notes-input" />
      <Button title={dirty ? "Save preparation" : "Saved"} disabled={!dirty} loading={saving} onPress={save} testID="prep-save-button" />
    </>
  );
}
