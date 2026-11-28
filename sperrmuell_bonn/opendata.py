"""Разбор CSV «Abfallplaner Müllabfuhrtermine» (bonnorange, открытые данные Бонна, CC BY 4.0).

Одна строка CSV = участок улицы (чётная и нечётная стороны со своими диапазонами номеров домов)
+ до 100 дат вывоза (колонки TERMIN000...). Для Sperrmüll на участок приходится 3 даты в год.

Поля, которые мы используем:
  STOFFART    "Sperrmüll" (остальные виды отходов пропускаем)
  STRASSE1    название улицы как в форме bonnorange («Bonner Str.»)
  ORTSTEIL1   район (может быть пустым), PLZ1 индекс
  HNR_GE_AB/BIS  диапазон чётных номеров, HNR_UG_AB/BIS нечётных; 9998/9999 = «и далее»; пусто = стороны нет
  HNR_NEG     номера, которые к участку НЕ относятся («76, 78, 80, 88»)
  STR_BEM1    пояснение, между какими улицами участок
  PLAN_BIS    конец периода данных (граница «календарь опубликован до»)
"""

from __future__ import annotations

import csv
import io
import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

log = logging.getLogger(__name__)

STOFF_SPERRMUELL = "sperrmüll"
OPEN_END = {9998, 9999}  # в файле «до конца улицы» записано как 9998 (чёт.) / 9999 (нечёт.)
_DATE = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$")
_NUM = re.compile(r"^\d+$")


@dataclass(frozen=True)
class Segment:
    dates: tuple[str, ...]  # ISO, по возрастанию
    even: tuple[int, int | None] | None  # (от, до|None=и далее); None = чётной стороны нет
    odd: tuple[int, int | None] | None
    exclude: tuple[str, ...]
    note: str

    def key(self) -> tuple:
        return (self.even, self.odd, self.exclude, self.note)


def _iso(value: str) -> str | None:
    m = _DATE.match(value or "")
    if not m:
        return None
    d, mo, y = (int(g) for g in m.groups())
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _range(lo: str, hi: str) -> tuple[int, int | None] | None:
    lo, hi = (lo or "").strip(), (hi or "").strip()
    if not lo and not hi:
        return None
    if not _NUM.match(lo):
        return None
    start = int(lo)
    end = int(hi) if _NUM.match(hi) else None
    if end is not None and end in OPEN_END:
        end = None
    return (start, end)


def _split_numbers(value: str) -> tuple[str, ...]:
    return tuple(p for p in re.split(r"[,\s;]+", (value or "").strip()) if p)


def parse_rows(text: str) -> tuple[list[dict], date | None]:
    """Возвращает (участки Sperrmüll, максимальная PLAN_BIS)."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""), delimiter=";")
    if not reader.fieldnames or "STRASSE1" not in reader.fieldnames or "STOFFART" not in reader.fieldnames:
        raise ValueError("Это не похоже на файл Abfallplaner: нет колонок STRASSE1/STOFFART")
    term_cols = [c for c in reader.fieldnames if c.startswith("TERMIN")]
    if not term_cols:
        raise ValueError("В файле нет колонок TERMIN***")

    out, latest_end, skipped = [], None, 0
    for row in reader:
        if (row.get("STOFFART") or "").strip().casefold() != STOFF_SPERRMUELL:
            continue
        name = (row.get("STRASSE1") or "").strip()
        dates = sorted({d for c in term_cols if (d := _iso(row.get(c) or ""))})
        if not name or not dates:
            skipped += 1
            continue
        even = _range(row.get("HNR_GE_AB"), row.get("HNR_GE_BIS"))
        odd = _range(row.get("HNR_UG_AB"), row.get("HNR_UG_BIS"))
        if (row.get("HNR_GE_AB") or row.get("HNR_UG_AB")) and even is None and odd is None:
            log.warning("Странный диапазон домов у %s: %r/%r", name, row.get("HNR_GE_AB"), row.get("HNR_UG_AB"))
        if even is None and odd is None:
            # у участка нет данных о номерах: считаем, что это вся улица
            even, odd = (2, None), (1, None)
        end = _iso(row.get("PLAN_BIS") or "")
        if end and (latest_end is None or end > latest_end.isoformat()):
            latest_end = date.fromisoformat(end)
        out.append(
            {
                "name": name,
                "district": (row.get("ORTSTEIL1") or "").strip(),
                "zip": (row.get("PLZ1") or "").strip(),
                "dates": dates,
                "even": even,
                "odd": odd,
                "exclude": _split_numbers(row.get("HNR_NEG") or ""),
                "note": (row.get("STR_BEM1") or "").strip(),
            }
        )
    if skipped:
        log.warning("Пропущено строк без названия или дат: %d", skipped)
    return out, latest_end


def merge_streets(rows: list[dict]) -> list[dict]:
    """Склеивает участки по (улица, район). Одинаковые участки из разных годов объединяют даты."""
    grouped: dict[tuple[str, str], dict] = {}
    for r in rows:
        g = grouped.setdefault((r["name"], r["district"]), {"zips": set(), "segs": {}})
        if r["zip"]:
            g["zips"].add(r["zip"])
        seg = Segment((), r["even"], r["odd"], r["exclude"], r["note"])
        g["segs"].setdefault(seg.key(), set()).update(r["dates"])

    streets = []
    for (name, district), g in grouped.items():
        segments = []
        for (even, odd, exclude, note), dates in g["segs"].items():
            seg = {"dates": sorted(dates)}
            if even:
                seg["even"] = list(even)
            if odd:
                seg["odd"] = list(odd)
            if exclude:
                seg["exclude"] = list(exclude)
            if note:
                seg["note"] = note
            segments.append(seg)
        segments.sort(key=lambda s: (s["even"][0] if "even" in s else 10**6, s["odd"][0] if "odd" in s else 10**6, s["dates"]))
        entry = {"name": name, "district": district, "zips": sorted(g["zips"]), "segments": segments}
        streets.append(entry)
    return sorted(streets, key=lambda s: (s["name"].casefold(), s["district"].casefold()))


def build_schedule(texts: list[tuple[str, str]], now: datetime) -> dict:
    """texts: [(имя источника, содержимое CSV)]. Возвращает содержимое schedule.json."""
    rows: list[dict] = []
    covered: date | None = None
    sources = []
    for name, text in texts:
        parsed, end = parse_rows(text)
        log.info("%s: участков Sperrmüll %d, период до %s", name, len(parsed), end)
        rows += parsed
        sources.append({"name": name, "rows": len(parsed), "until": end.isoformat() if end else None})
        if end and (covered is None or end > covered):
            covered = end
    streets = merge_streets(rows)
    all_dates = [d for s in streets for seg in s["segments"] for d in seg["dates"]]
    return {
        "version": 1,
        "generated_at": now.replace(microsecond=0).isoformat(),
        "covered_until": (covered.isoformat() if covered else (max(all_dates) if all_dates else None)),
        "sources": sources,
        "streets": streets,
    }
