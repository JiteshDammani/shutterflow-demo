import { useEffect, useState } from "react";
import { View } from "react-native";

import { mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { todayISO, useSettings } from "@/src/hooks";
import { spacing } from "@/src/theme";
import { Button, DateField, Field, Row, Sheet, SelectField } from "@/src/ui";

/** Records one payment installment (client receipt or team payout). */
export function PaymentSheet({ visible, onClose, path, title, balanceLabel, onSaved }: { visible: boolean; onClose: () => void; path: string; title: string; balanceLabel: string; onSaved?: (r: any) => void }) {
  const { data: s } = useSettings();
  const { toast } = useFeedback();
  const [v, setV] = useState({ amount: "", date: todayISO(), mode: "", reference: "", notes: "" });
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (visible && !v.mode && s?.payment_modes?.length) setV((x) => ({ ...x, mode: s.payment_modes[0] })); }, [visible, s, v.mode]);
  const save = async () => {
    const amount = Number(v.amount);
    if (!v.amount || isNaN(amount) || amount <= 0) return toast("Enter an amount greater than zero", "error");
    if (!v.mode) return toast("Choose a payment mode", "error");
    setSaving(true);
    try {
      const r = await mutate(path, "POST", { ...v, amount });
      toast("Payment recorded");
      setV({ amount: "", date: todayISO(), mode: "", reference: "", notes: "" });
      onClose();
      onSaved?.(r);
    } catch (e: any) { toast(e.message, "error"); } finally { setSaving(false); }
  };
  return (
    <Sheet visible={visible} onClose={onClose} title={title}>
      <Row label="Pending" value={balanceLabel} strong />
      <Field label="Amount *" value={v.amount} onChangeText={(t) => setV({ ...v, amount: t })} keyboardType="decimal-pad" testID="payment-amount-input" />
      <View style={{ flexDirection: "row", gap: spacing.sm }}>
        <DateField label="Date *" value={v.date} onChange={(t) => setV({ ...v, date: t })} testID="payment-date" />
      </View>
      <SelectField label="Mode *" value={v.mode} options={s?.payment_modes ?? []} onChange={(t) => setV({ ...v, mode: t })} testID="payment-mode-select" />
      <Field label="Reference (UTR / cheque no.)" value={v.reference} onChangeText={(t) => setV({ ...v, reference: t })} testID="payment-reference-input" />
      <Field label="Notes" value={v.notes} onChangeText={(t) => setV({ ...v, notes: t })} testID="payment-notes-input" />
      <Button title="Save payment" loading={saving} onPress={save} testID="payment-save-button" />
    </Sheet>
  );
}
