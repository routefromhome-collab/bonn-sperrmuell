// Telegram Mini App «Шпера Bonn»: список улиц на выбранный день. Логика дат и выборки вынесена в dates.js и schedule.js.
import { addDays, formatDayNumber, formatLong, formatWeekdayShort, isValidIso, putOutToPickup, todayBerlin, window7 } from "./dates.js";
import { isStale, lastPickupDate, streetsForPutOut } from "./schedule.js";
import { haptic, initTelegram, startParam } from "./tg.js";
import { STREETS, el, plural } from "./ui.js";
import { detectAdmin, diagnose, openAdmin } from "./admin.js";

const $ = (id) => document.getElementById(id);

const state = {
  start: todayBerlin(),
  selected: 0,
  query: "",
  schedule: null,
  days: [], // [{iso, stops, beyond}]
};

function banner(message, { kind = "warn", action } = {}) {
  const b = $("banner");
  b.className = `banner${kind === "error" ? " banner--error" : ""}`;
  b.replaceChildren(document.createTextNode(message));
  if (action) {
    const btn = el("button", "btn", action.label);
    btn.type = "button";
    btn.addEventListener("click", action.run);
    b.append(btn);
  }
  b.hidden = false;
}
const clearBanner = () => ($("banner").hidden = true);

// ---------- данные и производные ----------
function computeDays() {
  const last = lastPickupDate(state.schedule);
  state.days = window7(state.start).map((iso) => ({
    iso,
    stops: streetsForPutOut(state.schedule, iso),
    beyond: last === null || putOutToPickup(iso) > last, // календарь bonnorange ещё не опубликован
  }));
}
const currentDay = () => state.days[state.selected];

function visibleStops() {
  const q = state.query.trim().toLocaleLowerCase("de");
  const all = currentDay()?.stops ?? [];
  return q ? all.filter((s) => s.name.toLocaleLowerCase("de").includes(q)) : all;
}

// ---------- отрисовка ----------
function renderDays() {
  const nav = $("days");
  nav.replaceChildren();
  state.days.forEach((day, i) => {
    const b = el("button", "day");
    b.type = "button";
    b.setAttribute("aria-pressed", String(i === state.selected));
    b.append(
      el("span", "day__wd", formatWeekdayShort(day.iso)),
      el("span", "day__num", formatDayNumber(day.iso)),
      el("span", "day__cnt", day.beyond ? "—" : String(day.stops.length)),
    );
    b.addEventListener("click", () => {
      state.selected = i;
      state.query = "";
      $("search").value = "";
      haptic();
      render();
    });
    nav.append(b);
  });
}

function renderList(stops) {
  const day = currentDay();
  const list = $("list");
  list.replaceChildren();
  const total = day.stops.length;
  $("listTitle").textContent = formatLong(day.iso);
  if (day.beyond) {
    $("listSub").textContent = "Календарь на эту дату ещё не опубликован";
    list.append(el("li", "empty", "Данных на эту дату пока нет. Календарь на следующий год bonnorange публикует ближе к его началу."));
    return;
  }
  $("listSub").textContent = `Вывоз ${formatLong(putOutToPickup(day.iso))} · ${total} ${plural(total, STREETS)}${state.query && stops.length !== total ? ` (найдено ${stops.length})` : ""}`;
  if (!stops.length) {
    list.append(el("li", "empty", total ? "Ничего не найдено." : "В этот день вывоза нет."));
    return;
  }
  for (const s of stops) {
    const li = el("li", "row");
    li.append(el("span", "row__name", s.label));
    if (!s.whole && s.parts.length) {
      const details = s.parts.map((p) => p.text + (p.inferred ? " (ориентировочно)" : "")).join(" · ");
      li.append(el("span", "row__meta", details));
    }
    list.append(li);
  }
}

function render() {
  renderDays();
  renderList(visibleStops());
}

function setStart(iso) {
  if (!isValidIso(iso)) return;
  state.start = iso;
  state.selected = 0;
  state.query = "";
  $("search").value = "";
  $("date").value = iso;
  computeDays();
  render();
}

// ---------- запуск ----------
async function loadData() {
  try {
    const r = await fetch("data/schedule.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    state.schedule = await r.json();
  } catch (err) {
    console.error(err);
    banner("Не удалось загрузить данные.", { kind: "error", action: { label: "Повторить", run: init } });
    return false;
  }
  clearBanner();
  const inference = state.schedule?.inference;
  if (lastPickupDate(state.schedule) === null) {
    banner("Данные календаря пока не загружены. Загляните позже.");
  } else if (inference?.segments) {
    banner(
      `Ориентировочные даты: ${inference.segments} участков рассчитаны по совпадающим датам 2026 года; ${inference.unresolved} участков пока не подтверждены bonnorange.`
    );
  } else if (isStale(state.schedule)) {
    banner(`Данные обновлялись ${state.schedule.generated_at.slice(0, 10)}, возможны неточности.`);
  }
  return true;
}

async function init() {
  if (await loadData()) {
    computeDays();
    render();
  }
}

async function setupAdmin() {
  const admin = await detectAdmin();
  if (admin) {
    $("adminBtn").hidden = false;
    $("adminBtn").addEventListener("click", () => openAdmin({ start: state.start, days: 7, canUpdate: admin.canUpdate, canManage: admin.canManage }));
  }
}

function bindUi() {
  $("date").value = state.start;
  $("date").addEventListener("change", (e) => setStart(e.target.value));
  $("prev").addEventListener("click", () => setStart(addDays(state.start, -1)));
  $("next").addEventListener("click", () => setStart(addDays(state.start, 1)));
  $("search").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderList(visibleStops());
  });
  // 5 нажатий на заголовок за 3 секунды: диагностика админ-панели (показывает только данные самого пользователя)
  let taps = [];
  document.querySelector(".top__title").addEventListener("click", async (e) => {
    if (e.target.closest("#adminBtn")) return;
    const now = Date.now();
    taps = [...taps.filter((t) => now - t < 3000), now];
    if (taps.length < 5) return;
    taps = [];
    banner("Проверяю…");
    banner((await diagnose()).join("\n"), { action: { label: "Закрыть", run: clearBanner } });
  });
}

initTelegram();
const sp = startParam();
if (sp && isValidIso(sp)) state.start = sp;
bindUi();
init();
setupAdmin();
