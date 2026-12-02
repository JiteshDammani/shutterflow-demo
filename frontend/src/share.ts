import * as Print from "expo-print";
import * as Sharing from "expo-sharing";
import { File, Paths } from "expo-file-system";
import { Linking, Platform, Share } from "react-native";

import { formatMoney, fmtDate, fmtTime, Settings } from "@/src/hooks";

export async function openWhatsApp(phone: string, text: string) {
  const url = `https://wa.me/${phone}?text=${encodeURIComponent(text)}`;
  await Linking.openURL(url); // opens WhatsApp when installed, otherwise WhatsApp web in the browser
}

export async function shareText(text: string) {
  const r = await Share.share({ message: text });
  return r.action === Share.sharedAction;
}

const esc = (s: any) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

/** Events table of a quotation: one row per event, with its photographers and the role split below. */
function eventsHtml(q: any) {
  const evs: any[] = q.events ?? [];
  if (!evs.length) return "";
  const rows = evs.map((e) => {
    const n = e.photographers_needed || 0;
    const roles = (e.roles ?? []).map((r: any) => `<div>${esc(`${r.count} × ${r.role}`)}</div>`).join("");
    return `<tr><td><b>${esc(e.sub_event || e.event_type)}</b>${e.sub_event && e.event_type ? `<div class=muted>${esc(e.event_type)}</div>` : ""}</td>
    <td>${esc(fmtDate(e.event_date, true))}</td><td>${e.start_time ? `${esc(fmtTime(e.start_time))} – ${esc(fmtTime(e.end_time))}` : "-"}</td><td>${esc(e.venue || "-")}</td>
    <td>${roles || (n ? String(n) : "-")}</td></tr>`;
  }).join("");
  return `<table><tr><th>Event</th><th>Date</th><th>Time</th><th>Venue</th><th>Crew</th></tr>${rows}</table>`;
}

export function quoteHtml(q: any, s: Settings) {
  const m = (v: number) => esc(formatMoney(v, s));
  const simple = (q.items ?? []).every((i: any) => i.kind === "addon"); // services by name + one final amount (no price table)
  const rows = q.items
    .map((i: any, n: number) => `<tr><td>${n + 1}</td><td>${esc(i.description)}</td><td class=r>${i.quantity}</td><td class=r>${m(i.rate)}</td><td class=r>${m(i.amount)}</td></tr>`)
    .join("");
  const logo = s.logo ? `<img src="${s.logo}" style="height:64px;width:64px;object-fit:contain;border-radius:8px"/>` : "";
  return `<html><head><meta name=viewport content="width=device-width"/><style>
  body{font-family:Helvetica,Arial,sans-serif;color:#18181B;padding:28px;font-size:12px}
  .top{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid #E8A33D;padding-bottom:14px}
  h1{margin:0;font-size:22px} .muted{color:#71717A} table{width:100%;border-collapse:collapse;margin-top:16px}
  th{background:#18181B;color:#fff;text-align:left;padding:8px;font-size:11px} td{padding:8px;border-bottom:1px solid #E4E4E7}
  .r{text-align:right} .tot td{border:none;padding:4px 8px} .grand td{font-size:15px;font-weight:bold;border-top:2px solid #18181B}
  .box{background:#F4F4F5;border-radius:8px;padding:12px;margin-top:14px;white-space:pre-wrap}</style></head><body>
  <div class=top><div style="display:flex;gap:12px;align-items:center">${logo}<div><h1>${esc(s.studio_name)}</h1><div class=muted>${esc(s.tagline)}</div>
  <div class=muted>${esc([s.phone, s.email, s.website].filter(Boolean).join(" · "))}</div><div class=muted>${esc(s.address)}</div>
  ${s.gst_or_tax_id ? `<div class=muted>${esc(s.tax_label)}: ${esc(s.gst_or_tax_id)}</div>` : ""}</div></div>
  <div style="text-align:right"><div style="font-size:18px;font-weight:bold">QUOTATION</div><div>${esc(q.number)}${q.revision > 1 ? ` (Rev ${q.revision})` : ""}</div>
  <div class=muted>Date: ${esc(fmtDate(q.updated_at))}</div><div class=muted>Valid until: ${esc(fmtDate(q.valid_until))}</div></div></div>
  <table style="margin-top:14px"><tr><td style="border:none;padding:0;vertical-align:top"><b>Bill to</b><br/>${esc(q.client_name)}<br/>${esc(q.client_phone)}</td>
  <td style="border:none;padding:0;vertical-align:top">${(q.events ?? []).length ? `<b>${esc(q.event_type)}</b>` : `<b>Event</b><br/>${esc(q.event_type)} · ${esc(fmtDate(q.event_date, true))}<br/>${esc(fmtTime(q.start_time))} – ${esc(fmtTime(q.end_time))}<br/>${esc(q.venue)}`}</td></tr></table>
  ${eventsHtml(q)}
  ${q.details ? `<div class=box>${esc(q.details)}</div>` : ""}
  ${simple ? `${(q.items ?? []).length ? `<div class=box><b>Services included</b><br/>${(q.items ?? []).map((i: any) => esc(i.description)).join(" · ")}</div>` : ""}
  <table class=tot style="width:55%;margin-left:45%"><tr class=grand><td>Final amount</td><td class=r>${m(q.total)}</td></tr></table>` : `<table><tr><th>#</th><th>Description</th><th class=r>Qty</th><th class=r>Rate</th><th class=r>Amount</th></tr>${rows}</table>
  <table class=tot style="width:55%;margin-left:45%"><tr><td>Subtotal</td><td class=r>${m(q.subtotal)}</td></tr>
  ${q.discount_value ? `<tr><td>Discount</td><td class=r>- ${m(q.discount_value)}</td></tr>` : ""}
  ${q.tax ? `<tr><td>${esc(s.tax_label)} (${q.tax_percent}%)</td><td class=r>${m(q.tax)}</td></tr>` : ""}
  <tr class=grand><td>Total</td><td class=r>${m(q.total)}</td></tr>
  ${q.advance_amount ? `<tr><td>Advance to confirm</td><td class=r>${m(q.advance_amount)}</td></tr>` : ""}</table>`}
  ${q.notes ? `<div class=box><b>Notes</b><br/>${esc(q.notes)}</div>` : ""}${q.terms ? `<div class=box><b>Terms & Conditions</b><br/>${esc(q.terms)}</div>` : ""}
  </body></html>`;
}

/** Generates a PDF and opens the Android share sheet. Throws with a readable message on failure. */
export async function sharePdf(html: string, name: string) {
  if (Platform.OS === "web") {
    await Print.printAsync({ html });
    return;
  }
  const { uri } = await Print.printToFileAsync({ html });
  if (!(await Sharing.isAvailableAsync())) throw new Error("Sharing is not available on this device");
  await Sharing.shareAsync(uri, { mimeType: "application/pdf", dialogTitle: name, UTI: "com.adobe.pdf" });
}

export async function shareJsonFile(data: any, filename: string) {
  const text = JSON.stringify(data, null, 1);
  if (Platform.OS === "web") {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
    a.download = filename;
    a.click();
    return;
  }
  const f = new File(Paths.cache, filename);
  if (f.exists) f.delete();
  f.create();
  f.write(text);
  await Sharing.shareAsync(f.uri, { mimeType: "application/json", dialogTitle: filename });
}

export function tableHtml(title: string, s: Settings, sections: { heading: string; rows: (string | number)[][]; head?: string[] }[]) {
  const body = sections
    .map(
      (sec) =>
        `<h3>${esc(sec.heading)}</h3><table>${sec.head ? `<tr>${sec.head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr>` : ""}${sec.rows
          .map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`)
          .join("")}</table>`,
    )
    .join("");
  return `<html><head><style>body{font-family:Helvetica;padding:24px;font-size:11px;color:#18181B}h1{margin:0}h3{margin:18px 0 6px;border-bottom:2px solid #E8A33D}
  table{width:100%;border-collapse:collapse}th{background:#18181B;color:#fff;text-align:left;padding:6px}td{padding:6px;border-bottom:1px solid #E4E4E7}</style></head>
  <body><h1>${esc(s.studio_name)}</h1><div>${esc(title)}</div>${body}</body></html>`;
}
