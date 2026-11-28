import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, View } from "react-native";

import { api } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { fmtDate } from "@/src/hooks";
import { getPermission, PermState, requestPermission, scheduleAll } from "@/src/notify";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Button, Card, Empty, ErrorView, Loading, Screen, T } from "@/src/ui";

export default function Reminders() {
  const router = useRouter();
  const { colors } = useTheme();
  const { toast, confirm } = useFeedback();
  const [perm, setPerm] = useState<PermState>("undetermined");
  const [busy, setBusy] = useState(false);
  const q = useQuery<any>({ queryKey: ["reminders"], queryFn: () => api("/reminders") });
  useEffect(() => { getPermission().then(setPerm).catch(() => setPerm("unsupported")); }, []);

  const schedule = async () => {
    setBusy(true);
    try {
      let p = await getPermission();
      if (p === "undetermined" || p === "denied") {
        const go = await confirm({ title: "Allow reminders?", message: "ShutterFlow will remind you about events, payments, team and delivery deadlines at your chosen time. Next, Android will ask for notification permission.", confirmText: "Continue", cancelText: "Not now" });
        if (!go) return;
        p = await requestPermission();
      }
      setPerm(p);
      if (p !== "granted") return toast(p === "blocked" ? "Notifications are blocked. Open Settings to allow them." : "Permission not granted. Reminders are still listed here.", "error");
      const n = await scheduleAll(q.data.items, q.data.notify_time);
      toast(`${n} reminder notification${n === 1 ? "" : "s"} scheduled`);
    } catch (e: any) { toast(`Could not schedule notifications: ${e.message ?? ""}`, "error"); } finally { setBusy(false); }
  };
  const items = q.data?.items ?? [];
  return (
    <Screen title="Reminders" subtitle={q.data ? `Daily at ${q.data.notify_time}` : undefined} testID="reminders-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}>
      <Card>
        <T v="h3">Phone notifications</T>
        <T v="caption">
          {perm === "unsupported" ? "Not available in the web preview — use the Android app." : perm === "granted" ? "Allowed. Tap below to refresh the schedule after changes." : perm === "blocked" ? "Blocked in Android settings." : "Not allowed yet."}
        </T>
        {perm === "blocked" ? (
          <Button icon="settings-outline" title="Open Settings" onPress={() => Linking.openSettings()} testID="reminders-open-settings" />
        ) : perm !== "unsupported" ? (
          <Button icon="notifications-outline" title="Schedule reminder notifications" loading={busy} disabled={!q.data?.enabled} onPress={schedule} testID="reminders-schedule-button" />
        ) : null}
        {q.data && !q.data.enabled && <T v="caption" color={colors.warning}>Reminders are turned off in Settings.</T>}
      </Card>
      {q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : items.length === 0 ? (
        <Empty icon="checkmark-done-outline" title="All caught up" subtitle="Nothing due based on your reminder rules." />
      ) : items.map((r: any, i: number) => (
        <Card key={`${r.id}-${i}`} index={i} testID={`reminder-${r.kind}-${i}`} onPress={() => router.push(r.booking_id ? `/bookings/${r.booking_id}` : `/quotes/${r.quotation_id}`)}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
            <T v="h3" style={{ flex: 1 }}>{r.title}</T>
            <Badge text={fmtDate(r.trigger_date)} />
          </View>
          <T v="caption">{r.body}</T>
        </Card>
      ))}
    </Screen>
  );
}
