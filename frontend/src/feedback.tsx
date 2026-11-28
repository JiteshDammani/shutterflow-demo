import React, { createContext, useCallback, useContext, useRef, useState } from "react";
import { Text, View } from "react-native";
import Animated, { FadeInUp, FadeOutUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { openWhatsApp, shareText } from "@/src/share";
import { fonts, radius, spacing, useTheme } from "@/src/theme";
import { Button, Field, Sheet, T } from "@/src/ui";

type ConfirmOpts = { title: string; message: string; confirmText?: string; cancelText?: string | null; danger?: boolean; input?: string };
type MsgParams = { kind: string; booking_id?: string; quotation_id?: string; payment_id?: string; assignment_id?: string; deliverable_ids?: string[]; recipient?: string; title?: string };
type Ctx = {
  toast: (msg: string, tone?: "success" | "error" | "info") => void;
  confirm: (o: ConfirmOpts) => Promise<boolean>;
  prompt: (o: ConfirmOpts) => Promise<string | null>;
  message: (p: MsgParams) => void;
};
const FeedbackContext = createContext<Ctx>({} as Ctx);
export const useFeedback = () => useContext(FeedbackContext);

export function FeedbackProvider({ children }: { children: React.ReactNode }) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const [toastState, setToast] = useState<{ msg: string; tone: string; id: number } | null>(null);
  const [dlg, setDlg] = useState<(ConfirmOpts & { resolve: (v: string | null) => void }) | null>(null);
  const [input, setInput] = useState("");
  const [msg, setMsg] = useState<(MsgParams & { text: string; phone: string; stage: "compose" | "confirm"; loading?: boolean; error?: string }) | null>(null);
  const timer = useRef<any>(null);

  const toast = useCallback((m: string, tone: "success" | "error" | "info" = "success") => {
    clearTimeout(timer.current);
    setToast({ msg: m, tone, id: Date.now() });
    timer.current = setTimeout(() => setToast(null), 3200);
  }, []);
  const prompt = useCallback((o: ConfirmOpts) => new Promise<string | null>((resolve) => { setInput(""); setDlg({ ...o, resolve }); }), []);
  const confirm = useCallback(async (o: ConfirmOpts) => (await prompt(o)) !== null, [prompt]);
  const close = (v: string | null) => { dlg?.resolve(v); setDlg(null); };

  const message = useCallback((p: MsgParams) => {
    setMsg({ ...p, text: "", phone: "", stage: "compose", loading: true });
    api<{ text: string; phone: string }>("/messages/render", { method: "POST", body: p })
      .then((r) => setMsg((m) => m && { ...m, text: r.text, phone: r.phone, loading: false }))
      .catch((e) => setMsg((m) => m && { ...m, loading: false, error: e.message }));
  }, []);
  const log = (status: string) =>
    msg && api("/messages/log", { method: "POST", body: { kind: msg.kind, status, booking_id: msg.booking_id, quotation_id: msg.quotation_id, assignment_id: msg.assignment_id, recipient: msg.recipient ?? msg.phone } }).catch(() => null);

  const toneBg = toastState?.tone === "error" ? colors.error : toastState?.tone === "info" ? colors.surfaceInverse : colors.success;
  return (
    <FeedbackContext.Provider value={{ toast, confirm, prompt, message }}>
      {children}
      {toastState && (
        <Animated.View key={toastState.id} entering={FadeInUp} exiting={FadeOutUp} pointerEvents="none" style={{ position: "absolute", top: insets.top + spacing.sm, left: spacing.lg, right: spacing.lg }}>
          <View testID="toast" style={{ backgroundColor: toneBg, borderRadius: radius.md, padding: spacing.md, elevation: 6 }}>
            <Text style={{ color: colors.onSuccess, fontFamily: fonts.semibold, fontSize: 14 }}>{toastState.msg}</Text>
          </View>
        </Animated.View>
      )}
      <Sheet visible={!!dlg} onClose={() => close(null)} title={dlg?.title ?? ""}>
        <T testID="confirm-message">{dlg?.message}</T>
        {dlg?.input !== undefined && <Field label={dlg.input} value={input} onChangeText={setInput} testID="confirm-input" multiline />}
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          {dlg?.cancelText !== null && <Button style={{ flex: 1 }} variant="secondary" title={dlg?.cancelText ?? "Cancel"} onPress={() => close(null)} testID="confirm-cancel-button" />}
          <Button style={{ flex: 1 }} variant={dlg?.danger ? "danger" : "primary"} title={dlg?.confirmText ?? "Confirm"} testID="confirm-ok-button"
            disabled={dlg?.input !== undefined && !input.trim()} onPress={() => close(dlg?.input !== undefined ? input.trim() : "ok")} />
        </View>
      </Sheet>
      <Sheet visible={!!msg} onClose={() => setMsg(null)} title={msg?.title ?? "WhatsApp message"}>
        {msg?.loading ? <T>Preparing message…</T> : msg?.error ? (
          <T testID="message-error" color={colors.error}>{msg.error}</T>
        ) : msg?.stage === "compose" ? (
          <>
            <T v="caption">To: +{msg.phone} — review/edit, then open WhatsApp. You confirm sending inside WhatsApp; ShutterFlow cannot send automatically.</T>
            <Field label="Message" value={msg.text} onChangeText={(t) => setMsg({ ...msg, text: t })} multiline testID="message-text-input" />
            <Button icon="logo-whatsapp" title="Open in WhatsApp" testID="message-open-whatsapp-button" onPress={async () => {
              try { await openWhatsApp(msg.phone, msg.text); await log("opened"); setMsg({ ...msg, stage: "confirm" }); }
              catch { toast("Could not open WhatsApp. Use Share instead.", "error"); }
            }} />
            <Button variant="secondary" icon="share-social-outline" title="Share via other app" testID="message-share-button" onPress={async () => {
              try { if (await shareText(msg.text)) { await log("share_sheet"); toast("Shared"); setMsg(null); } }
              catch { toast("Sharing failed. Please retry.", "error"); }
            }} />
          </>
        ) : (
          <>
            <T testID="message-confirm-question">Did you press send in WhatsApp?</T>
            <T v="caption">We only record it as sent when you confirm.</T>
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              <Button style={{ flex: 1 }} variant="secondary" title="Not sent" testID="message-not-sent-button" onPress={() => { toast("Not marked as sent", "info"); setMsg(null); }} />
              <Button style={{ flex: 1 }} title="Yes, sent" testID="message-confirm-sent-button" onPress={async () => { await log("confirmed_sent"); toast("Recorded as sent"); setMsg(null); }} />
            </View>
          </>
        )}
      </Sheet>
    </FeedbackContext.Provider>
  );
}
