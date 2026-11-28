import { useState } from "react";
import { View } from "react-native";

import { mutate } from "@/src/api";
import { PaymentSheet } from "@/src/booking/payment-sheet";
import { useFeedback } from "@/src/feedback";
import { fmtDate, todayISO, useMoney, useSettings } from "@/src/hooks";
import { spacing, useTheme } from "@/src/theme";
import { Badge, Button, Card, DateField, Field, IconButton, Row, Section, SelectField, Sheet, T } from "@/src/ui";

export function MoneyTab({ data }: { data: any }) {
  const b = data.booking;
  const f = b.finance;
  const money = useMoney();
  const { colors } = useTheme();
  const { data: s } = useSettings();
  const { toast, prompt, confirm, message } = useFeedback();
  const [pay, setPay] = useState(false);
  const [exp, setExp] = useState(false);
  const [e, setE] = useState({ category: "", amount: "", date: todayISO(), notes: "" });

  const addExpense = async () => {
    const amount = Number(e.amount);
    if (!amount || amount <= 0) return toast("Enter an amount greater than zero", "error");
    try { await mutate(`/bookings/${b.id}/expenses`, "POST", { ...e, amount }); toast("Expense added"); setExp(false); setE({ category: "", amount: "", date: todayISO(), notes: "" }); }
    catch (er: any) { toast(er.message, "error"); }
  };
  return (
    <>
      <Card testID="finance-summary">
        <T v="label">Client (contract)</T>
        <Row label="Total agreed" value={money(f.total)} testID="finance-total" />
        <Row label="Received" value={money(f.received)} color={colors.success} testID="finance-received" />
        <Row label="Balance" value={money(f.balance)} strong testID="finance-balance" />
        <Badge text={f.payment_status} testID="finance-payment-status" />
      </Card>
      <Card>
        <T v="label">Profit (estimated, accrual)</T>
        <Row label="Team cost (agreed)" value={money(f.team_cost)} />
        <Row label="Other expenses" value={money(f.expenses)} />
        <Row label="Estimated profit" value={money(f.estimated_profit)} strong testID="finance-profit" />
        <T v="caption">Contract total − team cost − expenses, regardless of what has been collected.</T>
        <View style={{ height: 1, backgroundColor: colors.divider, marginVertical: spacing.xs }} />
        <T v="label">Cash so far</T>
        <Row label="Team paid / pending" value={`${money(f.team_paid)} / ${money(f.team_pending)}`} />
        <Row label="Net cash (received − paid out)" value={money(f.net_cash)} testID="finance-net-cash" />
      </Card>
      <Section title="Client payments" action={<Button small icon="add" title="Record" onPress={() => setPay(true)} testID="add-client-payment-button" />}>
        {data.payments.length === 0 && <T v="caption">No payments yet.</T>}
        {(() => { let run = 0; return data.payments.map((p: any) => {
          if (!p.voided) run += p.amount;
          return (
            <Card key={p.id} testID={`client-payment-${p.id}`} style={p.voided ? { opacity: 0.55 } : undefined}>
              <View style={{ flexDirection: "row", alignItems: "center" }}>
                <View style={{ flex: 1 }}>
                  <T v="h3">{money(p.amount)}{p.voided ? " (voided)" : ""}</T>
                  <T v="caption">{fmtDate(p.date)} · {p.mode}{p.reference ? ` · ${p.reference}` : ""}</T>
                  {!p.voided && <T v="caption">Cumulative {money(run)} · balance {money(f.total - run)}</T>}
                  {p.voided && <T v="caption">Reason: {p.void_reason}</T>}
                </View>
                {!p.voided && <IconButton name="logo-whatsapp" testID={`client-payment-${p.id}-whatsapp`} onPress={() => message({ kind: "payment_receipt", booking_id: b.id, payment_id: p.id, recipient: b.client_name, title: "Payment receipt" })} />}
                {!p.voided && <IconButton name="close-circle-outline" color={colors.error} testID={`client-payment-${p.id}-void`} onPress={async () => {
                  const reason = await prompt({ title: "Void payment?", message: "Voided payments stay in history but no longer count toward totals.", input: "Reason", confirmText: "Void", danger: true });
                  if (reason) { try { await mutate(`/payments/${p.id}/void`, "POST", { reason }); toast("Payment voided"); } catch (er: any) { toast(er.message, "error"); } }
                }} />}
              </View>
            </Card>
          );
        }); })()}
      </Section>
      <Section title="Expenses" action={<Button small icon="add" title="Add" onPress={() => setExp(true)} testID="add-expense-button" />}>
        {data.expenses.length === 0 && <T v="caption">No expenses recorded.</T>}
        {data.expenses.map((x: any) => (
          <Card key={x.id} testID={`expense-${x.id}`}>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <View style={{ flex: 1 }}><T v="h3">{x.category} · {money(x.amount)}</T><T v="caption">{fmtDate(x.date)}{x.notes ? ` · ${x.notes}` : ""}</T></View>
              <IconButton name="trash-outline" color={colors.error} testID={`expense-${x.id}-delete`} onPress={async () => {
                if (await confirm({ title: "Delete expense?", message: `${x.category} ${money(x.amount)} will be removed (logged in history).`, confirmText: "Delete", danger: true })) {
                  try { await mutate(`/expenses/${x.id}`, "DELETE"); toast("Expense deleted"); } catch (er: any) { toast(er.message, "error"); }
                }
              }} />
            </View>
          </Card>
        ))}
        <T v="caption">Team costs come from assignment rates (Team tab) and are not entered here.</T>
      </Section>
      <PaymentSheet visible={pay} onClose={() => setPay(false)} path={`/bookings/${b.id}/payments`} title="Record client payment" balanceLabel={money(f.balance)}
        onSaved={async (r) => {
          if (await confirm({ title: "Payment saved", message: `Received ${money(r.payment.amount)}. Total received ${money(r.finance.received)}, balance ${money(r.finance.balance)}. Send a receipt on WhatsApp?`, confirmText: "Prepare receipt", cancelText: "Later" }))
            message({ kind: "payment_receipt", booking_id: b.id, payment_id: r.payment.id, recipient: b.client_name, title: "Payment receipt" });
        }} />
      <Sheet visible={exp} onClose={() => setExp(false)} title="Add expense">
        <SelectField label="Category *" value={e.category} options={s?.expense_categories ?? []} onChange={(v) => setE({ ...e, category: v })} testID="expense-category-select" />
        <Field label="Amount *" value={e.amount} onChangeText={(v) => setE({ ...e, amount: v })} keyboardType="decimal-pad" testID="expense-amount-input" />
        <DateField label="Date *" value={e.date} onChange={(v) => setE({ ...e, date: v })} testID="expense-date" />
        <Field label="Notes" value={e.notes} onChangeText={(v) => setE({ ...e, notes: v })} testID="expense-notes-input" />
        <Button title="Save expense" onPress={addExpense} testID="expense-save-button" />
      </Sheet>
    </>
  );
}
