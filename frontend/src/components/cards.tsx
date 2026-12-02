import { useRouter } from "expo-router";
import { View } from "react-native";

import { useIsOwner } from "@/src/auth";
import { fmtDate, fmtTime, useMoney } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Card, Icon, Progress, T } from "@/src/ui";

/** `day`: the date the list is about (calendar day, dashboard "next event"). A multi-event booking then shows that day's events. */
export function BookingCard({ b, index = 0, showDate = true, day }: { b: any; index?: number; showDate?: boolean; day?: string }) {
  const router = useRouter();
  const money = useMoney();
  const owner = useIsOwner();
  const { colors } = useTheme();
  const evs: any[] = b.events ?? [];
  const multi = evs.length > 1;
  const focus: string = day ?? b.next_event_date ?? b.event_date;
  const dayEvents = multi ? evs.filter((e) => e.event_date === focus) : [];
  const dayCount = new Set(evs.map((e) => e.event_date)).size;
  return (
    <Card index={index} testID={`booking-card-${b.id}`} onPress={() => router.push(`/bookings/${b.id}`)}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
        <View style={{ flex: 1 }}>
          <T v="h3" numberOfLines={1}>{b.client_name}</T>
          <T v="caption">
            {multi
              ? `${b.event_type} · ${showDate ? `${fmtDate(focus, true)} · ` : ""}${evs.length} events${dayCount > 1 ? ` over ${dayCount} days` : ""}`
              : `${b.event_type} · ${showDate ? `${fmtDate(b.event_date, true)} · ` : ""}${fmtTime(b.start_time)}–${fmtTime(b.end_time)}`}
          </T>
        </View>
        <Badge text={b.status} />
      </View>
      {dayEvents.map((e) => (
        <T key={e.id} v="caption" color={e.team?.length ? undefined : colors.error} numberOfLines={1}>
          {`• ${e.sub_event || e.event_type} ${fmtTime(e.start_time)}–${fmtTime(e.end_time)}${e.photographers_needed ? ` · ${e.team?.length ?? 0}/${e.photographers_needed} team` : ""}`}
        </T>
      ))}
      {b.venue ? (
        <View style={{ flexDirection: "row", gap: 4, alignItems: "center" }}>
          <Icon name="location-outline" size={14} color={colors.muted} />
          <T v="caption" numberOfLines={1}>{b.venue}</T>
        </View>
      ) : null}
      <View style={{ flexDirection: "row", gap: 4, alignItems: "center" }}>
        <Icon name="people-outline" size={14} color={b.team?.length && !b.unstaffed_events ? colors.muted : colors.error} />
        <T v="caption" color={b.team?.length && !b.unstaffed_events ? undefined : colors.error} numberOfLines={1}>
          {!b.team?.length ? "No team assigned" : b.unstaffed_events ? `${b.unstaffed_events} event${b.unstaffed_events === 1 ? "" : "s"} without team` : [...new Set(b.team.map((t: any) => t.member_name))].join(", ")}
        </T>
      </View>
      {owner && b.finance ? (
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 2 }}>
          <T v="caption">Received {money(b.finance.received)} of {money(b.finance.total)}</T>
          <Badge text={b.finance.payment_status} />
        </View>
      ) : null}
      {b.prep_total ? (
        <View style={{ gap: 4, marginTop: 2 }}>
          <T v="caption">Prep {b.prep_done}/{b.prep_total}</T>
          <Progress value={b.prep_done} total={b.prep_total} />
        </View>
      ) : null}
    </Card>
  );
}

export function QuoteCard({ q, index = 0 }: { q: any; index?: number }) {
  const router = useRouter();
  const money = useMoney();
  return (
    <Card index={index} testID={`quote-card-${q.id}`} onPress={() => router.push(`/quotes/${q.id}`)}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
        <View style={{ flex: 1 }}>
          <T v="h3" numberOfLines={1}>{q.client_name}</T>
          <T v="caption">{q.number} · {q.event_type} · {fmtDate(q.event_date)}</T>
        </View>
        <View style={{ alignItems: "flex-end", gap: 4 }}>
          <Badge text={q.booking_id ? "Booked" : q.is_expired ? "Expired" : q.status} />
          <T v="h3">{money(q.total)}</T>
        </View>
      </View>
    </Card>
  );
}
