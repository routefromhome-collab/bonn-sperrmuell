"""Диагностика альтернативных адресов портала Bonn без изменения расписания."""
import html
import re
from .portal import URL, YEAR, ICAL_APP, fetch_ics, hidden_inputs

STREETS = (
    "Albert-Cahn-Weg",
    "Alter Fahrweg",
    "Am Cöllenhof",
    "Am Gymnicher Hof",
)

def inspect(street: str, number: int) -> None:
    ics, page = fetch_ics(street, number)
    print(f"\\n===== {street} / {number} =====")
    print("ICS:", bool(ics and "BEGIN:VCALENDAR" in ics))
    if ics:
        locations = sorted(set(re.findall(r"^LOCATION[^:]*:(.*)$", ics, re.M)))
        summaries = re.findall(r"^SUMMARY[^:]*:(.*)$", ics, re.M)
        print("LOCATIONS:", locations[:10])
        print("SUMMARIES:", summaries[:10])

    # Показываем все select, а не только Hausnummernwahl: портал может
    # предложить альтернативный Standort в другом поле формы.
    selects = re.findall(r"(?is)<select\\b.*?</select>", page)
    print("SELECT_COUNT:", len(selects))
    for block in selects[:12]:
        name = re.search(r'\\bname=["\\']([^"\\']+)', block, re.I)
        options = []
        for value, label in re.findall(
            r"(?is)<option\\b[^>]*value=["\\']([^"\\']*)["\\'][^>]*>(.*?)</option>",
            block,
        ):
            clean = re.sub(r"<[^>]+>", " ", label)
            options.append((html.unescape(value), html.unescape(" ".join(clean.split()))[:120]))
        print("SELECT:", name.group(1) if name else "?", "OPTIONS:", options[:30])

    for phrase in ("anderer passender Standort", "Hausnummernwahl", "Standort", "Hausnummer"):
        pos = page.lower().find(phrase.lower())
        if pos >= 0:
            print("CONTEXT", phrase, ":", re.sub(r"\\s+", " ", page[max(0, pos-350):pos+900])[:1250])

if __name__ == "__main__":
    for street in STREETS:
        for number in (1, 2):
            inspect(street, number)
