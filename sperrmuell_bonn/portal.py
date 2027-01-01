"""Временный источник дат 2027: портал Бонна (www5.bonn.de), пока нет CSV в Open Data.

  python -m sperrmuell_bonn.portal

Участки улиц берутся из текущего web/data/schedule.json (CSV 2026). Для каждого участка
запрашивается iCal по одному номеру дома; из него берутся только даты Sperrmüll.
Допущение: границы участков в 2027 году те же, что в 2026.
Ответы кэшируются, повторный запуск продолжает с места остановки.
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests


URL = "https://www5.bonn.de/WasteManagementBonnOrange/WasteManagementServlet"
ICAL_APP = "com.athos.kd.bonn.abfuhrtermine.AbfuhrTerminModel"
YEAR = "2027"
ROOT = Path(__file__).resolve().parent.parent
SCHEDULE = ROOT / "web" / "data" / "schedule.json"
CACHE = ROOT / "data" / "portal2027_cache.json"
BUDGET = 320 * 60   # секунд на один запуск
PAUSE = 0.5         # пауза между адресами, чтобы не нагружать портал
MIN_SHARE = 0.94    # меньше найденных участков = расписание не публикуем


def hidden_inputs(page: str) -> dict[str, str]:
    out = {}
    for tag in re.findall(r"<input\b[^>]*>", page, re.I):
        a = {k.lower(): html.unescape(v) for k, v in re.findall(r'([\w-]+)="([^"]*)"', tag)}
        if a.get("type", "").lower() == "hidden" and a.get("name"):
            out[a["name"]] = a.get("value", "")
    return out


def sperr_dates(ics: str, zips: list[str]) -> list[str] | None:
    """Даты вывоза Sperrmüll за YEAR. None = ответ не относится к нужному участку."""
    ics = re.sub(r"\r?\n[ \t]", "", ics)
    found = set()
    for ev in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", ics, re.S):
        if not re.search(r"^SUMMARY[^:]*:\s*Sperrm", ev, re.M):
            continue
        loc = re.search(r"^LOCATION[^:]*:.*?(\d{5})", ev, re.M)
        if zips and loc and loc.group(1) not in zips:
            return None  # одноимённая улица в другом районе
        day = re.search(r"^DTSTART[^:]*:(\d{8})", ev, re.M)
        if day and day.group(1).startswith(YEAR):
            d = day.group(1)
            found.add(f"{d[:4]}-{d[4:6]}-{d[6:]}")
    return sorted(found) or None


def fetch_ics(street: str, number: int, session=None, suffix: str = "") -> tuple[str | None, str]:
    """(iCal или None, страница после шага forward)."""
    s = session or requests.Session()
    r = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
    r.raise_for_status()
    r.encoding = "utf-8"
    form = hidden_inputs(r.text)
    form.update(Ort=street[0].upper(), Strasse=street, Hausnummer=str(number),
                Hausnummerzusatz=suffix, Zeitraum=f"Jahresübersicht {YEAR}")
    page = ""
    for action in ("CITYCHANGED", "forward", "filedownload_ICAL"):
        page = r.text
        form["SubmitAction"] = action
        if action == "filedownload_ICAL":
            form["ApplicationName"] = ICAL_APP
        r = s.post(URL, data=form, timeout=60)
        r.raise_for_status()
        r.encoding = "utf-8"
    return (r.text if "BEGIN:VCALENDAR" in r.text else None), page


def candidates(seg: dict) -> list[int]:
    """До четырёх номеров домов внутри участка."""
    excluded = set(seg.get("exclude", []))
    out = []
    for key in ("odd", "even"):
        if key in seg:
            lo, hi = seg[key]
            lo = lo or (1 if key == "odd" else 2)
            nums = [n for n in range(lo, lo + 40, 2) if (hi is None or n <= hi) and str(n) not in excluded]
            out += nums[:2]
    return out or [1, 2]


def offered(page: str, seg: dict) -> list[tuple[int, str]]:
    """Номера из списка «выберите подходящий номер», которые попадают в участок."""
    sel = re.search(r'(?is)<select[^>]*name="Hausnummernwahl".*?</select>', page)
    if not sel:
        return []
    excluded = set(seg.get("exclude", []))
    out = []
    for value in re.findall(r'(?i)<option value="([^"]*)"', sel.group(0)):
        m = re.match(r"\s*(\d+)\s*([a-zA-Z]?)", html.unescape(value))
        if not m or m.group(1) in excluded:
            continue
        n = int(m.group(1))
        key = "odd" if n % 2 else "even"
        if "even" not in seg and "odd" not in seg:
            out.append((n, m.group(2)))
        elif key in seg and (seg[key][0] or 0) <= n and (seg[key][1] is None or n <= seg[key][1]):
            out.append((n, m.group(2)))
    return out


def resolve(street: dict, seg: dict) -> list[str] | None:
    queue = [(n, "") for n in candidates(seg)]
    tried, from_list = set(), False
    while queue and len(tried) < 6:
        number, suffix = queue.pop(0)
        if (number, suffix) in tried:
            continue
        tried.add((number, suffix))
        ics, page = fetch_ics(street["name"], number, suffix=suffix)
        time.sleep(PAUSE)
        dates = sperr_dates(ics, street.get("zips", [])) if ics else None
        if dates:
            return dates
        if "anderer passender Standort" in page:
            return None  # портал не даёт выбрать адрес на этой улице
        choices = offered(page, seg)
        if choices and not from_list:
            from_list = True
            queue = choices[:4]
    return None


def main() -> int:
    base = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    if str(base.get("covered_until", "")).startswith(YEAR):
        print(f"В schedule.json уже есть {YEAR} год, делать нечего")
        return 0
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    jobs = [(json.dumps([s["name"], s["district"], candidates(g)], ensure_ascii=False), s, g)
            for s in base["streets"] for g in s["segments"]]
    cached_ok = sum(bool(cache.get(k)) for k, _, _ in jobs)
    cached_miss = sum(k in cache and cache[k] is None for k, _, _ in jobs)
    print(
        f"Участков: {len(jobs)}, успешных в кэше: {cached_ok}, "
        f"неудачных попыток: {cached_miss}"
    )

    start, errors, asked = time.monotonic(), 0, 0
    for key, street, seg in jobs:
        # Успешные результаты повторно не запрашиваем.
        # None означает неудачную попытку — её нужно повторить.
        if key in cache and cache[key] is not None:
            continue
        if time.monotonic() - start > BUDGET:
            print("Лимит времени: запустите workflow ещё раз, он продолжит")
            break
        try:
            cache[key] = resolve(street, seg)
            errors = 0
        except requests.RequestException as exc:
            errors += 1
            print(f"{street['name']}: {exc}")
            if errors >= 10:
                print("10 ошибок подряд, останавливаюсь")
                break
            time.sleep(errors * 5)
            continue
        asked += 1
        if asked == 25 and not any(cache.values()):
            print("Первые 25 участков без дат: портал отвечает не так, как ожидалось. Стоп.")
            return 2
        if asked % 100 == 0:
            print(f"{asked}: найдено {sum(map(bool, cache.values()))}", flush=True)
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    found = sum(bool(cache.get(k)) for k, _, _ in jobs)
    share = found / len(jobs)
    missing = sorted({s["name"] for k, s, _ in jobs if not cache.get(k)})
    print(f"Найдено участков: {found} из {len(jobs)} ({share:.1%})")
    print("Без дат:", ", ".join(missing) or "нет")
    if share < MIN_SHARE:
        print("Покрытие мало, schedule.json не меняю")
        return 2

    streets = []
    for s in base["streets"]:
        segs = []
        for g in s["segments"]:
            dates = cache.get(json.dumps([s["name"], s["district"], candidates(g)], ensure_ascii=False))
            if dates:
                segs.append({**g, "dates": dates})
        if segs:
            partial = {"partial": True} if len(segs) < len(s["segments"]) else {}
            streets.append({**s, "segments": segs, **partial})
    base.update(generated_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                covered_until=f"{YEAR}-12-31", streets=streets, unresolved=len(jobs) - found,
                sources=[{"name": "www5.bonn.de (iCal)", "rows": found, "until": f"{YEAR}-12-31"}])
    SCHEDULE.write_text(json.dumps(base, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("schedule.json обновлён")
    return 0


if __name__ == "__main__":
    sys.exit(main())
