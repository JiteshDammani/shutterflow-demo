import { useRouter } from "expo-router";
import { View } from "react-native";

import { useIsOwner } from "@/src/auth";
import { fmtDate, fmtTime, useMoney } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Card, Icon, Progress, T } from "@/src/ui";

export function BookingCard({ b, index = 0, showDate = true }: { b: any; index?: number; showDate?: boolean }) {
  const router = useRouter();
  const money = useMoney();
  const owner = useIsOwner();
  const { colors } = useTheme();
  return (
    <Card index={index} testID={`booking-card-${b.id}`} onPress={() => router.push(`/bookings/${b.id}`)}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: spacing.sm }}>
        <View style={{ flex: 1 }}>
          <T v="h3" numberOfLines={1}>{b.client_name}</T>
          <T v="caption">
            {b.event_type} · {showDate ? `${fmtDate(b.event_date, true)} · ` : ""}{fmtTime(b.start_time)}–{fmtTime(b.end_time)}
          </T>
        </View>
        <Badge text={b.status} />
      </View>
      {b.venue ? (
        <View style={{ flexDirection: "row", gap: 4, alignItems: "center" }}>
          <Icon name="location-outline" size={14} color={colors.muted} />
          <T v="caption" numberOfLines={1}>{b.venue}</T>
        </View>
      ) : null}
      <View style={{ flexDirection: "row", gap: 4, alignItems: "center" }}>
        <Icon name="people-outline" size={14} color={b.team?.length ? colors.muted : colors.error} />
        <T v="caption" color={b.team?.length ? undefined : colors.error} numberOfLines={1}>
          {b.team?.length ? b.team.map((t: any) => `${t.member_name} (${t.role})`).join(", ") : "No team assigned"}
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
