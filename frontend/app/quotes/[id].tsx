import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { api, ApiError, mutate } from "@/src/api";
import { EventSummaryCard } from "@/src/components/event-editor";
import { useFeedback } from "@/src/feedback";
import { fmtDate, fmtDateTime, useMoney, useSettings, withCapacity } from "@/src/hooks";
import { quoteHtml, sharePdf } from "@/src/share";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Button, Card, ErrorView, Loading, Row, Screen, Section, SelectField, T } from "@/src/ui";

export default function QuoteDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const money = useMoney();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast, confirm, message } = useFeedback();
  const [busy, setBusy] = useState("");
  const q = useQuery<any>({ queryKey: ["quote", id], queryFn: () => api(`/quotations/${id}`) });
  if (q.isLoading || !s) return <Screen title="Quotation"><Loading /></Screen>;
  if (q.isError) return <Screen title="Quotation"><ErrorView message={(q.error as Error).message} onRetry={() => q.refetch()} /></Screen>;
  const d = q.data;
  const locked = !!d.booking_id;
  const accepted = d.status === s.quote_accepted_status;

  const run = async (key: string, fn: () => Promise<any>) => {
    setBusy(key);
    try { await fn(); } catch (e: any) { toast(e.message || "Failed. Please retry.", "error"); } finally { setBusy(""); }
  };
  const events: any[] = d.events ?? [];
  const simple = d.items.every((i: any) => i.kind === "addon"); // new style: services by name + one final amount
  const convert = () => run("convert", async () => {
    const attempt = async (overlap: boolean): Promise<any> => {
      try {
        return await withCapacity((ok) => mutate(`/quotations/${id}/convert`, "POST", { confirm_capacity: ok, confirm_overlap: overlap }), confirm);
      } catch (e) {
        if (e instanceof ApiError && e.code === "event_overlap" && !overlap) {
          const go = await confirm({ title: "Events overlap", message: `${(e.data?.overlaps ?? []).join("\n")}\n\nConvert anyway?`, confirmText: "Convert anyway", cancelText: "Go back" });
          return go ? attempt(true) : null;
        }
        throw e;
      }
    };
    const b = await attempt(false);
    if (b) { toast("Booking created"); router.replace(`/bookings/${b.id}`); }
  });

  return (
    <Screen title={d.number} subtitle={`${d.client_name} · Rev ${d.revision}`} testID="quote-detail-screen" onRefresh={() => q.refetch()} refreshing={q.isRefetching}>
      <View style={{ flexDirection: "row", gap: spacing.sm, alignItems: "center" }}>
        <Badge text={locked ? "Converted to booking" : d.status} testID="quote-status-badge" />
        {d.is_expired && <Badge text="Validity expired" />}
        <T v="caption">Valid until {fmtDate(d.valid_until)}</T>
      </View>
      <Card>
        <Row label="Client" value={`${d.client_name} · ${d.client_phone}`} />
        {d.details ? <T v="caption">{d.details}</T> : null}
      </Card>
      <Section title={`Events (${events.length})`} testID="quote-events-section">
        {events.map((e, i) => <EventSummaryCard key={e.id} e={e} index={i} />)}
      </Section>
      {simple ? (
        <Card>
          {d.items.length > 0 && <><T v="label">Services</T><T testID="quote-services">{d.items.map((i: any) => i.description).join(", ")}</T></>}
          <Row label="Final amount" value={money(d.total)} strong testID="quote-total" />
        </Card>
      ) : (
      <Card>
        {d.items.map((i: any, n: number) => <Row key={n} label={`${i.description} × ${i.quantity} @ ${money(i.rate)}`} value={money(i.amount)} />)}
        <View style={{ height: 1, backgroundColor: colors.divider, marginVertical: spacing.xs }} />
        <Row label="Subtotal" value={money(d.subtotal)} />
        {d.discount_value ? <Row label="Discount" value={`- ${money(d.discount_value)}`} /> : null}
        {d.tax ? <Row label={`${s.tax_label} (${d.tax_percent}%)`} value={money(d.tax)} /> : null}
        <Row label="Total" value={money(d.total)} strong testID="quote-total" />
        {d.advance_amount ? <Row label="Advance to confirm" value={money(d.advance_amount)} /> : null}
      </Card>
      )}
      <Section title="Share">
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          <Button style={{ flex: 1 }} icon="document-outline" title="PDF" variant="secondary" loading={busy === "pdf"} testID="quote-pdf-button"
            onPress={() => run("pdf", async () => { try { await sharePdf(quoteHtml(d, s), `${d.number}.pdf`); } catch (e: any) { throw new Error(`PDF could not be created or shared: ${e.message ?? ""}. Tap PDF to retry.`); } })} />
          <Button style={{ flex: 1 }} icon="logo-whatsapp" title="WhatsApp" testID="quote-whatsapp-button" onPress={() => message({ kind: "quotation", quotation_id: id, recipient: d.client_name, title: "Send quotation" })} />
        </View>
        <T v="caption">Tip: share the PDF to WhatsApp, then send the summary message. Confirming “sent” marks a draft as {s.quote_sent_status}.</T>
      </Section>
      {!locked && (
        <Section title="Status">
          <SelectField label="Quotation status" value={d.status} options={s.quote_statuses} testID="quote-status-select"
            onChange={(v) => run("status", async () => { await mutate(`/quotations/${id}/status`, "POST", { status: v }); toast(`Marked ${v}`); })} />
          {accepted ? (
            <Button icon="calendar" variant="accent" title="Convert to booking" loading={busy === "convert"} onPress={convert} testID="quote-convert-button" />
          ) : <T v="caption">Mark as “{s.quote_accepted_status}” to convert it into a booking (checks the daily limit).</T>}
        </Section>
      )}
      {locked && <Button icon="open-outline" title="Open booking" onPress={() => router.push(`/bookings/${d.booking_id}`)} testID="quote-open-booking-button" />}
      <View style={{ flexDirection: "row", gap: spacing.sm }}>
        {!locked && !accepted && <Button style={{ flex: 1 }} variant="secondary" icon="create-outline" title="Edit" onPress={() => router.push(`/quotes/edit?id=${id}`)} testID="quote-edit-button" />}
        <Button style={{ flex: 1 }} variant="secondary" icon="copy-outline" title="Duplicate" loading={busy === "dup"} testID="quote-duplicate-button"
          onPress={() => run("dup", async () => { const n = await mutate(`/quotations/${id}/duplicate`, "POST"); toast(`Created ${n.number}`); router.replace(`/quotes/${n.id}`); })} />
      </View>
      {d.status === s.quote_draft_status && !d.revisions?.length && (
        <Button variant="danger" icon="trash-outline" title="Delete draft" testID="quote-delete-button" onPress={async () => {
          if (await confirm({ title: "Delete draft?", message: "This draft was never sent. It will be permanently removed.", confirmText: "Delete", danger: true }))
            run("del", async () => { await mutate(`/quotations/${id}`, "DELETE"); toast("Draft deleted"); router.back(); });
        }} />
      )}
      {d.revisions?.length > 0 && (
        <Section title="Revision history">
          {d.revisions.map((r: any, n: number) => (
            <Card key={n}><Row label={`Rev ${r.revision} · ${r.status} · archived ${fmtDateTime(r.archived_at)}`} value={money(r.total)} /></Card>
          ))}
        </Section>
      )}
    </Screen>
  );
}
