import { Image } from "expo-image";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { useFeedback } from "@/src/feedback";
import { usesNativeTabs } from "@/src/navigation";
import { shareJsonFile } from "@/src/share";
import { makeStyles, radius, spacing, useTheme } from "@/src/theme";
import { Badge, Icon, IconName, T } from "@/src/ui";

export default function More() {
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const { colors } = useTheme();
  const router = useRouter();
  const { user, signOut } = useAuth();
  const { toast, confirm } = useFeedback();
  const [busy, setBusy] = useState(false);
  const owner = user?.role === "owner";

  const items: { label: string; sub: string; icon: IconName; onPress: () => void; owner?: boolean; id: string }[] = [
    { id: "clients", label: "Clients", sub: "Leads, history and balances", icon: "person-outline", onPress: () => router.push("/clients") },
    { id: "team", label: "Team", sub: "Members, roles, availability", icon: "people-outline", onPress: () => router.push("/team") },
    { id: "reports", label: "Reports", sub: "Bookings, money, team, clients", icon: "bar-chart-outline", onPress: () => router.push("/reports"), owner: true },
    { id: "reminders", label: "Reminders", sub: "Due items & phone notifications", icon: "notifications-outline", onPress: () => router.push("/reminders") },
    { id: "settings", label: "Settings", sub: "Studio, lists, rules, templates", icon: "settings-outline", onPress: () => router.push("/settings"), owner: true },
    {
      id: "backup", label: busy ? "Preparing backup…" : "Backup & export", sub: "Download all data as a JSON file", icon: "cloud-download-outline", owner: true,
      onPress: async () => {
        setBusy(true);
        try { await shareJsonFile(await api("/backup"), `shutterflow-backup-${new Date().toISOString().slice(0, 10)}.json`); toast("Backup ready"); }
        catch (e: any) { toast(e.message || "Backup failed. Retry.", "error"); }
        finally { setBusy(false); }
      },
    },
  ];
  return (
    <ScrollView style={s.root} contentContainerStyle={{ paddingTop: insets.top + spacing.md, padding: spacing.lg, gap: spacing.md, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }} testID="more-screen">
      <T v="h2">More</T>
      <View style={s.profile}>
        {user?.picture ? <Image source={{ uri: user.picture }} style={s.avatar} /> : <View style={s.avatar} />}
        <View style={{ flex: 1 }}>
          <T v="h3">{user?.name}</T>
          <T v="caption">{user?.email}</T>
        </View>
        <Badge text={owner ? "Owner" : "Staff"} testID="more-role-badge" />
      </View>
      {!owner && <T v="caption">Staff accounts don’t see quotations, payments, expenses, reports or settings.</T>}
      <View style={s.group}>
        {items.filter((i) => !i.owner || owner).map((i, n) => (
          <Pressable key={i.id} testID={`more-${i.id}`} onPress={i.onPress} style={({ pressed }) => [s.item, n > 0 && s.divider, pressed && { backgroundColor: colors.surfaceTertiary }]}>
            <View style={s.icon}><Icon name={i.icon} color={colors.onAccentSoft} /></View>
            <View style={{ flex: 1 }}><T v="h3">{i.label}</T><T v="caption">{i.sub}</T></View>
            <Icon name="chevron-forward" size={18} color={colors.muted} />
          </Pressable>
        ))}
      </View>
      <Pressable testID="more-signout" onPress={async () => (await confirm({ title: "Sign out?", message: "You'll need to sign in with Google again.", confirmText: "Sign out", danger: true })) && signOut()} style={[s.group, s.item]}>
        <View style={[s.icon, { backgroundColor: colors.errorSoft }]}><Icon name="log-out-outline" color={colors.error} /></View>
        <T v="h3" color={colors.error}>Sign out</T>
      </Pressable>
    </ScrollView>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  profile: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: c.surfaceSecondary, padding: spacing.lg, borderRadius: radius.md, borderWidth: 1, borderColor: c.border },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: c.surfaceTertiary },
  group: { backgroundColor: c.surfaceSecondary, borderRadius: radius.md, borderWidth: 1, borderColor: c.border, overflow: "hidden" },
  item: { flexDirection: "row", alignItems: "center", gap: spacing.md, padding: spacing.lg, minHeight: 64 },
  divider: { borderTopWidth: 1, borderTopColor: c.divider },
  icon: { width: 40, height: 40, borderRadius: 12, backgroundColor: c.accentSoft, alignItems: "center", justifyContent: "center" },
}));
