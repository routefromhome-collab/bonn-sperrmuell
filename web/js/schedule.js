// Выборка улиц Бонна из schedule.json (см. sperrmuell_bonn/opendata.py).
// Правило D-1 (намеренное): вывоз в день P -> выставляют в P-1; в списке показываем день выставления.
import { putOutToPickup } from "./dates.js";

/** Человекочитаемый диапазон: «чётные 2–4, нечётные 1–17», открытые концы: «от 6». */
const WORDS = {
  ru: { even: "чётные", odd: "нечётные", from: "от", except: "кроме" },
  de: { even: "gerade", odd: "ungerade", from: "ab", except: "außer" }, // для постов в канале (канал немецкий)
};
export function describeRanges(seg, lang = "ru") {
  const w = WORDS[lang];
  const part = (label, r) => (r ? `${label} ${r[1] == null ? `${w.from} ${r[0]}` : r[0] === r[1] ? r[0] : `${r[0]}–${r[1]}`}` : null);
  const text = [part(w.even, seg.even), part(w.odd, seg.odd)].filter(Boolean).join(", ");
  return seg.exclude?.length ? `${text}, ${w.except} ${seg.exclude.join(", ")}` : text;
}

const isWholeStreet = (seg) => (!seg.even || (seg.even[0] <= 2 && seg.even[1] == null)) && (!seg.odd || (seg.odd[0] <= 1 && seg.odd[1] == null)) && !seg.exclude?.length;

/**
 * Улицы, где в день выставления `putOutIso` Sperrmüll (вывоз на следующий день).
 * У улицы бывает несколько участков с разными датами: тогда показываем, какие дома попадают именно в этот день.
 * @returns {{name: string, district: string, label: string, parts: {text: string, note: string}[], whole: boolean}[]}
 */
export function streetsForPutOut(schedule, putOutIso) {
  const target = putOutToPickup(putOutIso);
  const streets = schedule?.streets ?? [];
  const nameCount = new Map();
  for (const s of streets) nameCount.set(s.name, (nameCount.get(s.name) ?? 0) + 1);

  const out = [];
  for (const s of streets) {
    const hit = s.segments.filter((seg) => seg.dates.includes(target));
    if (!hit.length) continue;
    // участки с этой датой покрывают всю улицу, если среди них есть «вся улица» или других участков нет вовсе
    // Inferred dates must remain visibly distinguishable, even when they cover a whole street.
    // partial: часть участков улицы без дат, поэтому «вся улица» по числу участков не выводится.
    const whole = !s.partial && !hit.some((seg) => seg.inferred) &&
      ((hit.length === s.segments.length && !hit.some((seg) => seg.exclude?.length)) || hit.some(isWholeStreet));
    const label = nameCount.get(s.name) > 1 && s.district ? `${s.name} (${s.district})` : s.name;
    out.push({
      name: s.name,
      district: s.district,
      label,
      whole,
      parts: whole ? [] : hit.map((seg) => ({
        text: describeRanges(seg),
        de: describeRanges(seg, "de"),
        note: seg.note ?? "",
        inferred: Boolean(seg.inferred),
      })),
    });
  }
  return out.sort((a, b) => a.label.localeCompare(b.label, "de", { sensitivity: "base", numeric: true }));
}

/** Граница, до которой есть данные (PLAN_BIS из CSV). За ней «нет в списке» не значит «вывоза нет». */
export function lastPickupDate(schedule) {
  if (schedule?.covered_until) return schedule.covered_until;
  let max = null;
  for (const s of schedule?.streets ?? []) for (const seg of s.segments) for (const d of seg.dates) if (!max || d > max) max = d;
  return max;
}

/** Данные старше этого срока (дней) помечаем устаревшими. CSV обновляется раз в год, поэтому порог большой. */
export const STALE_DAYS = 400;
export function isStale(schedule, nowMs = Date.now()) {
  const t = Date.parse(schedule?.generated_at ?? "");
  return !Number.isFinite(t) || nowMs - t > STALE_DAYS * 86_400_000;
}
