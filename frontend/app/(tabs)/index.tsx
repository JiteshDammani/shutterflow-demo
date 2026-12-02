import { useQuery } from "@tanstack/react-query";
import { Image } from "expo-image";
import { useRouter } from "expo-router";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { BookingCard, QuoteCard } from "@/src/components/cards";
import { fmtDate, useMoney, useSettings } from "@/src/hooks";
import { usesNativeTabs } from "@/src/navigation";
import { fonts, makeStyles, radius, spacing, useTheme } from "@/src/theme";
import { Badge, Card, Empty, ErrorView, Icon, IconName, Loading, Section, T } from "@/src/ui";

export default function Dashboard() {
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const { colors } = useTheme();
  const router = useRouter();
  const money = useMoney();
  const { user } = useAuth();
  const owner = user?.role === "owner";
  const { data: settings } = useSettings();
  const q = useQuery<any>({ queryKey: ["dashboard"], queryFn: () => api("/dashboard") });
  const d = q.data;
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;

  const actions: { label: string; icon: IconName; to: any; owner?: boolean }[] = [
    { label: "New quote", icon: "document-text-outline", to: "/quotes/edit", owner: true },
    { label: "New client", icon: "person-add-outline", to: "/clients/edit" },
    { label: "New booking", icon: "calendar-outline", to: "/bookings/edit", owner: true },
    { label: "Team", icon: "people-outline", to: "/team" },
  ];
  return (
    <View style={s.root} testID="dashboard-screen">
      <View style={[s.hero, { paddingTop: insets.top + spacing.md }]}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.md }}>
          <Image source={settings?.logo ? { uri: settings.logo } : require("../../assets/images/logo.png")} style={{ width: 40, height: 40, borderRadius: 10 }} />
          <View style={{ flex: 1 }}>
            <T v="caption" color={colors.borderStrong}>Hello, {user?.name?.split(" ")[0] ?? "there"}</T>
            <T v="h2" color={colors.onSurfaceInverse} numberOfLines={1} testID="dashboard-studio-name">{settings?.studio_name ?? "ShutterFlow"}</T>
          </View>
          <Pressable testID="dashboard-reminders-button" onPress={() => router.push("/reminders")} style={s.bell}>
            <Icon name="notifications-outline" color={colors.onSurfaceInverse} />
          </Pressable>
        </View>
        {d && (
          <View style={{ flexDirection: "row", gap: spacing.sm, marginTop: spacing.lg }}>
            <Stat label="Today" value={`${d.capacity_today.count}/${d.capacity_today.limit}`} sub="booked slots" testID="stat-today-capacity" />
            <Stat label="Confirmed" value={String(d.confirmed_upcoming)} sub="upcoming" testID="stat-confirmed" />
            {owner && d.money ? <Stat label="Pending" value={money(d.money.client_pending)} sub="from clients" testID="stat-client-pending" /> : null}
          </View>
        )}
      </View>
      <ScrollView
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: bottomChrome + spacing.xl }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} colors={[colors.brand]} />}
      >
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          {actions.filter((a) => !a.owner || owner).map((a) => (
            <Pressable key={a.label} testID={`quick-${a.label.replace(" ", "-").toLowerCase()}`} onPress={() => router.push(a.to)} style={({ pressed }) => [s.action, pressed && { opacity: 0.7 }]}>
              <View style={s.actionIcon}><Icon name={a.icon} color={colors.onAccentSoft} /></View>
              <T v="label" style={{ textAlign: "center" }}>{a.label}</T>
            </Pressable>
          ))}
        </View>
        {q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : d ? (
          <>
            {owner && d.money && (
              <View style={{ flexDirection: "row", gap: spacing.sm }}>
                <MoneyTile label="Received this month" value={money(d.money.received_this_month)} tone={colors.success} testID="money-received-month" />
                <MoneyTile label="Team payments due" value={money(d.money.team_due)} tone={colors.warning} testID="money-team-due" />
              </View>
            )}
            <Section title={`Today · ${fmtDate(d.capacity_today.date)}`}>
              {d.today.length ? d.today.map((b: any, i: number) => <BookingCard key={b.id} b={b} index={i} showDate={false} day={b.next_event_date} />) : <T v="caption">No events today.</T>}
            </Section>
            {(d.missing_team.length > 0 || d.incomplete_prep.length > 0 || d.pending_delivery.length > 0) && (
              <Section title="Needs attention" testID="attention-section">
                {d.missing_team.map((b: any) => <Alert key={`t${b.id}`} icon="people-outline" text={`No team: ${b.client_name} · ${fmtDate(b.next_event_date ?? b.event_date)}`} onPress={() => router.push(`/bookings/${b.id}`)} />)}
                {d.incomplete_prep.slice(0, 5).map((b: any) => <Alert key={`p${b.id}`} icon="checkbox-outline" text={`Prep ${b.prep_done}/${b.prep_total}: ${b.client_name} · ${fmtDate(b.next_event_date ?? b.event_date)}`} onPress={() => router.push(`/bookings/${b.id}`)} />)}
                {d.pending_delivery.map((b: any) => <Alert key={`d${b.id}`} icon="cloud-upload-outline" text={`Delivery pending: ${b.client_name} · ${fmtDate(b.event_date)}`} onPress={() => router.push(`/bookings/${b.id}`)} />)}
              </Section>
            )}
            <Section title="Upcoming (14 days)" action={<Pressable testID="see-calendar" onPress={() => router.push("/calendar")}><T v="label" color={colors.onAccentSoft}>Calendar</T></Pressable>}>
              {d.upcoming.length ? d.upcoming.map((b: any, i: number) => <BookingCard key={b.id} b={b} index={i} day={b.next_event_date} />) : <Empty title="No upcoming events" subtitle="Accepted quotations become bookings here." />}
            </Section>
            {owner && (
              <Section title="Quotations awaiting response">
                {d.quotes_awaiting?.length ? d.quotes_awaiting.map((x: any, i: number) => <QuoteCard key={x.id} q={x} index={i} />) : <T v="caption">Nothing awaiting a reply.</T>}
              </Section>
            )}
            <Section title="New inquiries">
              {d.new_clients.length ? d.new_clients.map((c: any) => (
                <Card key={c.id} onPress={() => router.push(`/clients/${c.id}`)} testID={`inquiry-${c.id}`}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                    <View style={{ flex: 1 }}><T v="h3">{c.name}</T><T v="caption">{[c.event_type, c.event_date && fmtDate(c.event_date)].filter(Boolean).join(" · ") || c.phone}</T></View>
                    <Badge text={c.status} />
                  </View>
                </Card>
              )) : <T v="caption">No new inquiries.</T>}
            </Section>
            <Section title="Team today">
              {d.team_today.length ? (
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.sm }}>
                  {d.team_today.map((m: any) => (
                    <Pressable key={m.id} onPress={() => router.push(`/team/${m.id}`)} testID={`team-today-${m.id}`} style={s.member}>
                      <View style={[s.dot, { backgroundColor: m.busy ? colors.warning : colors.success }]} />
                      <T v="label">{m.name}</T>
                      <T v="caption">{m.busy ? "Booked" : "Free"}</T>
                    </Pressable>
                  ))}
                </View>
              ) : <T v="caption">Add team members to see availability.</T>}
            </Section>
          </>
        ) : null}
      </ScrollView>
    </View>
  );
}

function Stat({ label, value, sub, testID }: { label: string; value: string; sub: string; testID: string }) {
  const s = useStyles();
  const { colors } = useTheme();
  return (
    <View style={s.stat}>
      <T v="caption" color={colors.borderStrong}>{label}</T>
      <Text testID={testID} style={{ fontFamily: fonts.heavy, fontSize: value.length > 9 ? 14 : 18, color: colors.accent }} numberOfLines={2}>{value}</Text>
      <T v="caption" color={colors.muted}>{sub}</T>
    </View>
  );
}

function MoneyTile({ label, value, tone, testID }: { label: string; value: string; tone: string; testID: string }) {
  return (
    <Card style={{ flex: 1 }}>
      <T v="caption">{label}</T>
      <T testID={testID} style={{ fontFamily: fonts.heavy, fontSize: 18, color: tone }} numberOfLines={1}>{value}</T>
    </Card>
  );
}

function Alert({ icon, text, onPress }: { icon: IconName; text: string; onPress: () => void }) {
  const { colors } = useTheme();
  return (
    <Pressable onPress={onPress} style={{ flexDirection: "row", gap: spacing.sm, alignItems: "center", backgroundColor: colors.warningSoft, padding: spacing.md, borderRadius: radius.md }}>
      <Icon name={icon} size={18} color={colors.warning} />
      <T style={{ flex: 1 }} color={colors.warning}>{text}</T>
      <Icon name="chevron-forward" size={16} color={colors.warning} />
    </Pressable>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  hero: { backgroundColor: c.surfaceInverse, paddingHorizontal: spacing.lg, paddingBottom: spacing.lg, borderBottomLeftRadius: radius.lg, borderBottomRightRadius: radius.lg },
  bell: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", backgroundColor: c.brandSecondary },
  stat: { flex: 1, backgroundColor: c.brandSecondary, borderRadius: radius.md, padding: spacing.md },
  action: { flex: 1, alignItems: "center", gap: spacing.xs, backgroundColor: c.surfaceSecondary, borderRadius: radius.md, paddingVertical: spacing.md, borderWidth: 1, borderColor: c.border },
  actionIcon: { width: 40, height: 40, borderRadius: 12, backgroundColor: c.accentSoft, alignItems: "center", justifyContent: "center" },
  member: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: spacing.md, height: 36, borderRadius: radius.pill, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  dot: { width: 8, height: 8, borderRadius: 4 },
}));
