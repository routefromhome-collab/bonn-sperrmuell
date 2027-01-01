import test from "node:test";
import assert from "node:assert/strict";
import { describeRanges, streetsForPutOut, lastPickupDate, isStale } from "../../web/js/schedule.js";
import { addDays, window7, putOutToPickup } from "../../web/js/dates.js";
import { buildDayMessage, chunkText, visibleLength, escapeHtml } from "../../web/js/message.js";

const SCHEDULE = {
  generated_at: "2026-11-20T00:00:00Z",
  covered_until: "2026-12-31",
  streets: [
    { name: "Ahr", district: "A", zips: [], segments: [{ dates: ["2026-12-01"], even: [2, null], odd: [1, null] }] },
    { name: "Bonner Str.", district: "B", zips: [], segments: [{ dates: ["2026-12-01"], even: [2, 20], odd: [1, 19] }, { dates: ["2026-12-08"], even: [22, null], odd: [21, null] }] },
    { name: "Reuterstr.", district: "X", zips: [], segments: [{ dates: ["2026-12-01"], even: [2, null], odd: [1, null] }] },
    { name: "Reuterstr.", district: "Y", zips: [], segments: [{ dates: ["2026-12-02"], even: [2, null], odd: [1, null] }] },
    { name: "Fried", district: "Z", zips: [], segments: [{ dates: ["2026-12-01"], even: [2, null], odd: [1, null], exclude: [258] }] },
  ],
};

test("describeRanges: диапазоны, открытый конец, одно число, исключения", () => {
  assert.equal(describeRanges({ even: [2, 4], odd: [1, 17] }), "чётные 2–4, нечётные 1–17");
  assert.equal(describeRanges({ even: [6, null] }), "чётные от 6");
  assert.equal(describeRanges({ odd: [5, 5] }), "нечётные 5");
  assert.equal(describeRanges({ even: [2, null], exclude: [258] }), "чётные от 2, кроме 258");
});

test("D-1: дата выставления = вывоз − 1 день", () => {
  assert.equal(putOutToPickup("2026-11-30"), "2026-12-01");
  const names = streetsForPutOut(SCHEDULE, "2026-11-30").map((s) => s.name);
  assert.deepEqual(names, ["Ahr", "Bonner Str.", "Fried", "Reuterstr."]);
  assert.deepEqual(streetsForPutOut(SCHEDULE, "2026-12-05"), []);
});

test("часть улицы: показываем только нужные дома; вся улица: без диапазонов", () => {
  const day1 = streetsForPutOut(SCHEDULE, "2026-11-30");
  const bonner = day1.find((s) => s.name === "Bonner Str.");
  assert.equal(bonner.whole, false);
  assert.deepEqual(bonner.parts.map((p) => p.text), ["чётные 2–20, нечётные 1–19"]);
  assert.equal(day1.find((s) => s.name === "Ahr").whole, true);
  assert.equal(day1.find((s) => s.name === "Fried").whole, false); // «кроме 258» это не вся улица
});

test("inferred segments are never hidden as whole-street confirmed data", () => {
  const schedule = {
    streets: [{ name: "Testweg", district: "Test", segments: [
      { dates: ["2027-04-10"], even: [2, null], odd: [1, null], inferred: true },
    ] }],
  };
  const [street] = streetsForPutOut(schedule, "2027-04-09");
  assert.equal(street.whole, false);
  assert.equal(street.parts[0].inferred, true);
  assert.equal(street.parts[0].text, "чётные от 2, нечётные от 1");
});

test("одноимённые улицы разных районов различаются в подписи", () => {
  const r = streetsForPutOut(SCHEDULE, "2026-11-30").filter((s) => s.name === "Reuterstr.");
  assert.deepEqual(r.map((s) => s.label), ["Reuterstr. (X)"]);
  assert.deepEqual(streetsForPutOut(SCHEDULE, "2026-12-01").map((s) => s.label), ["Reuterstr. (Y)"]);
});

test("граница данных и устаревание", () => {
  assert.equal(lastPickupDate(SCHEDULE), "2026-12-31");
  assert.equal(lastPickupDate({ streets: SCHEDULE.streets }), "2026-12-08");
  assert.equal(lastPickupDate({ streets: [] }), null);
  assert.equal(isStale(SCHEDULE, Date.parse("2026-12-01")), false);
  assert.equal(isStale(SCHEDULE, Date.parse("2028-01-01")), true);
  assert.equal(isStale({}), true);
});

test("window7: 7 дней подряд, переход через границу года", () => {
  const w = window7("2026-12-29");
  assert.equal(w.length, 7);
  assert.equal(w[3], "2027-01-01");
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
});

test("visibleLength не считает теги и адреса ссылок", () => {
  assert.equal(visibleLength('<b>ab</b> <a href="https://x.test/long/long/long">cd</a>'), 5);
  assert.equal(visibleLength("a &amp; b"), 5);
  assert.equal(escapeHtml('<a "x" & y>'), "&lt;a &quot;x&quot; &amp; y&gt;");
});

test("chunkText: короткий пост одним куском, длинный по видимой длине", () => {
  const short = buildDayMessage({ iso: "2026-11-29", stops: streetsForPutOut(SCHEDULE, "2026-11-30") });
  assert.equal(chunkText(short).length, 1);
  const stops = Array.from({ length: 300 }, (_, i) => ({ name: `Straße ${i}`, label: `Straße ${i}`, whole: true, parts: [] }));
  const chunks = chunkText(buildDayMessage({ iso: "2026-11-29", stops }));
  assert.ok(chunks.length > 1 && chunks.every((c) => visibleLength(c) <= 4096));
});

test("Telegram post marks inferred dates as estimated", () => {
  const post = buildDayMessage({
    iso: "2027-04-09",
    stops: [{ name: "Testweg", label: "Testweg", whole: false, parts: [
      { text: "чётные от 2", de: "gerade ab 2", inferred: true },
    ] }],
    mapLinks: false,
  });
  assert.match(post, /gerade ab 2 \(geschätzt\)/);
});

test("ссылки map содержат название и город, escape в атрибуте", () => {
  const t = buildDayMessage({ iso: "2026-11-29", stops: [{ name: "A&B", label: "A&B", whole: true, parts: [] }] });
  assert.match(t, /query=A%26B%2C(%20|\+)Bonn|query=A%26B%2CBonn/);
  assert.ok(t.includes("A&amp;B <a"));
});
