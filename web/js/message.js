// Текст поста для канала. Формат как в рабочем скрипте Бонна:
//   <b>Sperrmüll in der Stadt Bonn - 30.11.2026</b>
//   Street <a href="google maps">map</a>
import { putOutToPickup } from "./dates.js";

export const CITY = "Bonn";
export const TG_LIMIT = 4096; // лимит Telegram: считается ВИДИМЫЙ текст (без тегов и адресов ссылок)
const CHUNK_LIMIT = 4000; // запас на случай расхождений в подсчёте

export const escapeHtml = (s) => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");

/** 2026-11-30 -> 30.11.2026 */
export const formatDmy = (iso) => iso.split("-").reverse().join(".");

/** «Brunnenstr.» -> «Brunnenstraße»: Google лучше находит полное слово. */
export function expandStreet(name) {
  return String(name)
    .normalize("NFC")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/(^|[\s-])Str\.$/, "$1Straße")
    .replace(/([A-Za-zÄÖÜäöüß])str\.$/, "$1straße");
}

const mapUrl = (name) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${expandStreet(name)}, ${CITY}`)}`;

/** Длина текста так, как её считает Telegram: теги не считаются, сущности &amp; = 1 символ. */
export function visibleLength(html) {
  return [...String(html).replace(/<[^>]*>/g, "").replace(/&(amp|lt|gt|quot);/g, "_")].length;
}

/**
 * @param {{iso: string, stops: {label: string, whole: boolean, parts: {text: string}[]}[], mapLinks?: boolean}} p
 *   iso = день выставления (как в заголовке поста); mapLinks: ссылка «map» у каждой улицы (как в рабочем скрипте)
 */
export function buildDayMessage({ iso, stops, mapLinks = true }) {
  const date = formatDmy(iso);
  if (!stops.length) return `Sperrmüll ${date}\n\n❌ Keine Straßen mit diesem Termin.`;
  const lines = [`<b>Sperrmüll in der Stadt Bonn - ${date}</b>\n`];
  for (const s of stops) {
    let line = escapeHtml(s.label);
    if (!s.whole && s.parts.length) {
      const parts = s.parts.map((p) => (p.de ?? p.text) + (p.inferred ? " (geschätzt)" : "")).join("; ");
      line += ` <i>(${escapeHtml(parts)})</i>`;
    }
    if (mapLinks) line += ` <a href="${escapeHtml(mapUrl(s.name))}">map</a>`;
    lines.push(line);
  }
  return lines.join("\n");
}

/** Делит пост на части по видимой длине, не разрывая строку. Повторяет заголовок с «(продолжение)». */
export function chunkText(text, limit = CHUNK_LIMIT) {
  if (visibleLength(text) <= limit) return [text];
  const lines = text.split("\n");
  const head = lines[0].startsWith("<b>") ? lines[0] : null;
  const body = head ? lines.slice(1) : lines;
  const contHead = head ? `${head.replace("</b>", " (Fortsetzung)</b>")}\n` : "";
  const chunks = [];
  let cur = head ? [head] : [];
  let len = head ? visibleLength(head) : 0;
  for (const line of body) {
    const l = visibleLength(line) + 1;
    if (len + l > limit && cur.length > (head ? 1 : 0)) {
      chunks.push(cur.join("\n"));
      cur = contHead ? contHead.trimEnd().split("\n") : [];
      len = cur.reduce((n, c) => n + visibleLength(c) + 1, 0);
    }
    cur.push(line);
    len += l;
  }
  if (cur.length) chunks.push(cur.join("\n"));
  return chunks;
}
