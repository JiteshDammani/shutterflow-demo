import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

/** Local (on-device) reminder notifications. No push server involved. */
export type PermState = "granted" | "denied" | "blocked" | "undetermined" | "unsupported";

export async function getPermission(): Promise<PermState> {
  if (Platform.OS === "web") return "unsupported";
  const p = await Notifications.getPermissionsAsync();
  if (p.granted) return "granted";
  if (p.status === "undetermined") return "undetermined";
  return p.canAskAgain ? "denied" : "blocked";
}

export async function requestPermission(): Promise<PermState> {
  if (Platform.OS === "web") return "unsupported";
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("reminders", { name: "Reminders", importance: Notifications.AndroidImportance.HIGH });
  }
  const p = await Notifications.requestPermissionsAsync();
  if (p.granted) return "granted";
  return p.canAskAgain ? "denied" : "blocked";
}

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
});

/** Replaces all scheduled reminders. Items whose time already passed today fire in one minute. Returns count scheduled. */
export async function scheduleAll(items: { id: string; title: string; body: string; trigger_date: string }[], notifyTime: string) {
  await Notifications.cancelAllScheduledNotificationsAsync();
  const [h, m] = (notifyTime || "09:00").split(":").map(Number);
  const now = Date.now();
  let count = 0;
  for (const it of items.slice(0, 60)) {
    const [y, mo, d] = it.trigger_date.split("-").map(Number);
    let when = new Date(y, mo - 1, d, h, m, 0).getTime();
    if (when <= now) when = now + 60_000 + count * 5_000;
    await Notifications.scheduleNotificationAsync({
      content: { title: it.title, body: it.body, data: { id: it.id } },
      trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date: new Date(when), channelId: "reminders" },
    });
    count++;
  }
  return count;
}
