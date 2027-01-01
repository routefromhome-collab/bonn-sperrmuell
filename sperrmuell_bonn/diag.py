"""Диагностика нерешённых участков из реального schedule.json и кэша Portal 2027.

Не меняет расписание и кэш. По умолчанию проверяет первые 20 участков без
успешного результата; число можно изменить аргументом --limit.
"""
from __future__ import annotations

import argparse
import html
import json
import re

from .portal import CACHE, SCHEDULE, candidates, fetch_ics


def cache_key(street: dict, segment: dict) -> str:
    return json.dumps(
        [street["name"], street["district"], candidates(segment)],
        ensure_ascii=False,
    )


def inspect(street: dict, segment: dict) -> None:
    numbers = candidates(segment)
    print(
        f"\n===== {street['name']} / {street.get('district', '')} "
        f"/ ZIP={street.get('zips', [])} / candidates={numbers} =====",
        flush=True,
    )
    for number in numbers[:2]:
        ics, page = fetch_ics(street["name"], number)
        print(f"ADDRESS {street['name']} {number}; ICS={bool(ics)}", flush=True)
        if ics:
            locations = sorted(set(re.findall(r"^LOCATION[^:]*:(.*)$", ics, re.M)))
            summaries = re.findall(r"^SUMMARY[^:]*:(.*)$", ics, re.M)
            print("LOCATIONS:", locations[:10])
            print("SUMMARIES:", summaries[:10])

        # Inspect all select fields: Bonn's alternative-address selector may
        # use a field other than Hausnummernwahl.
        selects = re.findall(r"(?is)<select\b.*?</select>", page)
        print("SELECT_COUNT:", len(selects))
        for block in selects[:12]:
            name = re.search(r"""\bname=["']([^"']+)""", block, re.I)
            field = name.group(1) if name else "?"
            option_tags = re.findall(r"(?is)<option\b[^>]*>.*?</option>", block)
            options = []
            selected = []
            matches = []
            for tag in option_tags:
                value_match = re.search(r"""\bvalue=["']([^"']*)""", tag, re.I)
                value = html.unescape(value_match.group(1)) if value_match else ""
                label = re.sub(r"(?is)^.*?>|<.*?$", "", tag)
                label = html.unescape(" ".join(label.split()))
                is_selected = bool(re.search(r"\bselected\b", tag, re.I))
                if is_selected:
                    selected.append((value, label))
                if field == "Strasse" and street["name"].casefold() in (value.casefold(), label.casefold()):
                    matches.append((value, label, is_selected))
                if len(options) < 30:
                    options.append((value, label))
            print("SELECT:", field, "SELECTED:", selected, "OPTIONS_FIRST_30:", options)
            if field == "Strasse":
                print("REQUESTED_STREET:", street["name"], "EXACT_MATCHES:", matches)

        for phrase in (
            "anderer passender Standort", "Hausnummernwahl", "Standort", "Hausnummer"
        ):
            pos = page.lower().find(phrase.lower())
            if pos >= 0:
                context = re.sub(r"\s+", " ", page[max(0, pos - 350):pos + 900])
                print("CONTEXT", phrase, ":", context[:1250])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20,
                        help="сколько нерешённых участков проверить (0 = все)")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit должен быть >= 0")

    base = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    unresolved = [
        (street, segment)
        for street in base["streets"]
        for segment in street["segments"]
        if not cache.get(cache_key(street, segment))
    ]
    print(
        f"Всего участков в schedule.json: "
        f"{sum(len(s['segments']) for s in base['streets'])}",
        flush=True,
    )
    print(f"Нерешённых участков по текущему кэшу: {len(unresolved)}", flush=True)

    selected = unresolved if args.limit == 0 else unresolved[:args.limit]
    print(f"Будет проверено: {len(selected)}", flush=True)
    for street, segment in selected:
        inspect(street, segment)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
