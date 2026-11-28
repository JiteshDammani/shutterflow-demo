import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";

import { api } from "@/src/api";
import { useIsOwner } from "@/src/auth";
import { useFeedback } from "@/src/feedback";
import { fmtDate, todayISO, useMoney, useSettings } from "@/src/hooks";
import { sharePdf, tableHtml } from "@/src/share";
import { spacing, useTheme } from "@/src/theme";
import { Button, Card, Chips, DateField, Empty, ErrorView, Loading, Row, Screen, Section, SelectField, T } from "@/src/ui";

const iso = (d: Date) => d.toISOString().slice(0, 10);
function preset(p: string) {
  const n = new Date();
  if (p === "This month") return [iso(new Date(n.getFullYear(), n.getMonth(), 1, 12)), iso(new Date(n.getFullYear(), n.getMonth() + 1, 0, 12))];
  if (p === "Last month") return [iso(new Date(n.getFullYear(), n.getMonth() - 1, 1, 12)), iso(new Date(n.getFullYear(), n.getMonth(), 0, 12))];
  if (p === "Next 3 months") return [todayISO(), iso(new Date(n.getFullYear(), n.getMonth() + 3, n.getDate(), 12))];
  return [`${n.getFullYear()}-01-01`, `${n.getFullYear()}-12-31`];
}

export default function ReportsGuard() {
  const owner = useIsOwner();
  if (!owner) return <Screen title="Not available"><Empty icon="lock-closed-outline" title="Owner only" subtitle="Ask the studio owner for this information." testID="owner-only-view" /></Screen>;
  return <Reports />;
}

function Reports() {
  const money = useMoney();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast } = useFeedback();
  const [p, setP] = useState("This month");
  const [[start, end], setRange] = useState(preset("This month"));
  const [type, setType] = useState("");
  const [busy, setBusy] = useState(false);
  const qs = new URLSearchParams({ start, end, ...(type ? { event_type: type } : {}) });
  const q = useQuery<any>({ queryKey: ["reports", qs.toString()], queryFn: () => api(`/reports?${qs}`) });
  const r = q.data;

  const exportPdf = async () => {
    if (!r || !s) return;
    setBusy(true);
    try {
      await sharePdf(tableHtml(`Report ${fmtDate(start)} – ${fmtDate(end)}${type ? ` · ${type}` : ""}`, s, [
        { heading: "Accrual (contract basis)", rows: Object.entries(r.accrual).map(([k, v]) => [k.replace(/_/g, " "), k.includes("count") ? String(v) : money(v as number)]) },
        { heading: "Cash flow (by payment date)", rows: [["Money in", money(r.cash.money_in)], ["Team paid out", money(r.cash.team_paid_out)], ["Expenses", money(r.cash.expenses_out)], ["Net", money(r.cash.net)]] },
        { heading: "Bookings", head: ["Date", "Client", "Type", "Status", "Total", "Received", "Est. profit"], rows: r.bookings.list.map((b: any) => [b.date, b.client, b.event_type, b.status, money(b.total), money(b.received), money(b.profit)]) },
        { heading: "Team", head: ["Member", "Assignments", "Payable", "Paid", "Pending"], rows: r.team.map((t: any) => [t.name, t.assignments, money(t.payable), money(t.paid), money(t.pending)]) },
        { heading: "Clients", head: ["Client", "Bookings", "Contracted", "Received", "Balance"], rows: r.clients.map((c: any) => [c.name, c.bookings, money(c.contracted), money(c.received), money(c.balance)]) },
      ]), "ShutterFlow report");
    } catch (e: any) { toast(`Export failed: ${e.message ?? ""}. Retry.`, "error"); } finally { setBusy(false); }
  };

  return (
    <Screen title="Reports" testID="reports-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}
      right={<Button small icon="share-outline" title="PDF" loading={busy} disabled={!r} onPress={exportPdf} testID="reports-export-button" />}>
      <View style={{ marginHorizontal: -spacing.lg }}>
        <Chips options={["This month", "Last month", "This year", "Next 3 months", "Custom"]} value={p} onChange={(x) => { setP(x); if (x !== "Custom") setRange(preset(x)); }} testID="reports-preset" />
      </View>
      {p === "Custom" && (
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          <DateField label="From" value={start} onChange={(v) => setRange([v, end])} testID="reports-from" />
          <DateField label="To" value={end} onChange={(v) => setRange([start, v])} testID="reports-to" />
        </View>
      )}
      <SelectField label="Event type" value={type} placeholder="All types" options={[{ label: "All types", value: "" }, ...(s?.event_types ?? []).map((x: string) => ({ label: x, value: x }))]} onChange={setType} testID="reports-type-select" />
      <T v="caption">{fmtDate(start)} – {fmtDate(end)}</T>
      {q.isLoading ? <Loading /> : q.isError ? <ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /> : r && (
        <>
          <Section title="Bookings">
            <Card>
              <Row label="Total bookings" value={r.bookings.total} testID="report-bookings-total" />
              <Row label="Active" value={r.bookings.active} />
              <Row label="Cancelled / inactive" value={r.bookings.cancelled} testID="report-bookings-cancelled" />
              {r.bookings.by_status.map((x: any) => <Row key={x.label} label={`Status · ${x.label}`} value={x.count} />)}
              {r.bookings.by_event_type.map((x: any) => <Row key={x.label} label={`Type · ${x.label}`} value={x.count} />)}
              {r.bookings.by_month.map((x: any) => <Row key={x.label} label={`Month · ${x.label}`} value={x.count} />)}
            </Card>
          </Section>
          <Section title="Profit (accrual — what you've earned)">
            <Card testID="report-accrual">
              <Row label={`Quotations created (${r.accrual.quotation_count})`} value={money(r.accrual.quotation_total)} />
              <Row label="Contract total" value={money(r.accrual.contract_total)} testID="report-contract-total" />
              <Row label="Client received" value={money(r.accrual.client_received)} />
              <Row label="Client pending" value={money(r.accrual.client_pending)} testID="report-client-pending" />
              <Row label="Team payable" value={money(r.accrual.team_payable)} />
              <Row label="Team paid / pending" value={`${money(r.accrual.team_paid)} / ${money(r.accrual.team_pending)}`} />
              <Row label="Expenses" value={money(r.accrual.expenses)} />
              <Row label="Estimated profit" value={money(r.accrual.estimated_profit)} strong color={colors.success} testID="report-profit" />
              <T v="caption">For events dated in this range: contract − team cost − expenses.</T>
            </Card>
          </Section>
          <Section title="Cash flow (money that actually moved)">
            <Card testID="report-cash">
              <Row label="Money in (client payments)" value={money(r.cash.money_in)} />
              <Row label="Team paid out" value={money(r.cash.team_paid_out)} />
              <Row label="Expenses" value={money(r.cash.expenses_out)} />
              <Row label="Net cash" value={money(r.cash.net)} strong testID="report-net-cash" />
              {r.cash.expenses_by_category.map((x: any) => <Row key={x.label} label={`· ${x.label}`} value={money(x.amount)} />)}
              <T v="caption">By payment/expense date within the range.</T>
            </Card>
          </Section>
          <Section title="Team">
            {r.team.length === 0 && <T v="caption">No assignments in range.</T>}
            {r.team.map((t: any) => (
              <Card key={t.name}><T v="h3">{t.name} · {t.assignments} events</T><Row label="Payable · paid · pending" value={`${money(t.payable)} · ${money(t.paid)} · ${money(t.pending)}`} /></Card>
            ))}
          </Section>
          <Section title="Clients">
            {r.clients.map((c: any) => (
              <Card key={c.name}><T v="h3">{c.name} · {c.bookings} booking{c.bookings > 1 ? "s" : ""}</T><Row label="Contracted · received · balance" value={`${money(c.contracted)} · ${money(c.received)} · ${money(c.balance)}`} /></Card>
            ))}
          </Section>
        </>
      )}
    </Screen>
  );
}
