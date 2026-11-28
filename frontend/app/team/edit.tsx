import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Switch, View } from "react-native";

import { api, mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Button, Field, Loading, Screen, Section, SelectField, T } from "@/src/ui";

export default function MemberEdit() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const router = useRouter();
  const { colors } = useTheme();
  const { toast } = useFeedback();
  const { data: s } = useSettings();
  const existing = useQuery<any>({ queryKey: ["member", id], queryFn: () => api(`/team/${id}`), enabled: !!id });
  const [v, setV] = useState({ name: "", phone: "", roles: [] as string[], notes: "", active: true });
  const [rates, setRates] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const m = existing.data?.member;
    if (m) { setV({ name: m.name, phone: m.phone, roles: m.roles, notes: m.notes ?? "", active: m.active }); setRates(Object.fromEntries(Object.entries(m.default_rates ?? {}).map(([k, x]) => [k, String(x)]))); }
  }, [existing.data]);
  const save = async () => {
    const default_rates: Record<string, number> = {};
    for (const r of v.roles) if (rates[r]?.trim()) { const n = Number(rates[r]); if (isNaN(n) || n < 0) return toast(`Rate for ${r} must be a number`, "error"); default_rates[r] = n; }
    setSaving(true);
    try {
      const out = await mutate(id ? `/team/${id}` : "/team", id ? "PUT" : "POST", { ...v, default_rates });
      toast("Team member saved");
      router.replace(`/team/${out.id}`);
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  if (id && existing.isLoading) return <Screen title="Member"><Loading /></Screen>;
  return (
    <Screen title={id ? "Edit member" : "New team member"} testID="member-edit-screen" footer={<Button style={{ flex: 1 }} title="Save" loading={saving} onPress={save} testID="member-save-button" />}>
      <Field label="Name *" value={v.name} onChangeText={(t) => setV({ ...v, name: t })} testID="member-name-input" autoCapitalize="words" />
      <Field label="WhatsApp number *" value={v.phone} onChangeText={(t) => setV({ ...v, phone: t })} keyboardType="phone-pad" testID="member-phone-input" />
      <SelectField label="Roles / specializations *" multi value={v.roles} options={s?.team_roles ?? []} onChange={(r) => setV({ ...v, roles: r })} testID="member-roles-select" />
      {v.roles.length > 0 && (
        <Section title="Default rate per role (optional)">
          {v.roles.map((r) => <Field key={r} label={r} value={rates[r] ?? ""} onChangeText={(t) => setRates({ ...rates, [r]: t })} keyboardType="decimal-pad" testID={`member-rate-${r}`} />)}
          <T v="caption">Used as the starting rate when assigning; each event’s rate stays editable.</T>
        </Section>
      )}
      <Field label="Notes" value={v.notes} onChangeText={(t) => setV({ ...v, notes: t })} multiline testID="member-notes-input" />
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 48 }}>
        <T>Active (available for assignments)</T>
        <Switch value={v.active} onValueChange={(a) => setV({ ...v, active: a })} testID="member-active-switch" trackColor={{ true: colors.accent, false: colors.borderStrong }} thumbColor={colors.surfaceSecondary} />
      </View>
      <View style={{ height: spacing.sm }} />
    </Screen>
  );
}
