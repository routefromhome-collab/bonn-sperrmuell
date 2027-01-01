"""Read-only diagnostic for the Bonn portal's dependent address fields."""
from __future__ import annotations
import argparse, html, json, re
import requests
from .portal import YEAR, SCHEDULE, CACHE, candidates, fetch_ics, sperr_dates, offered

def norm(value: str) -> str:
    return " ".join(html.unescape(value).replace("\xa0", " ").split()).casefold()

def select_options(page: str, name: str):
    pattern = rf"""(?is)<select\b[^>]*name=["']{re.escape(name)}["'][^>]*>(.*?)</select>"""
    match = re.search(pattern, page)
    if not match:
        return []
    result = []
    for option in re.findall(r"(?is)<option\b[^>]*>.*?</option>", match.group(1)):
        value = re.search(r"""(?i)\bvalue=["']([^"']*)""", option)
        label = re.sub(r"(?is)^.*?>|<.*?$", "", option)
        result.append((html.unescape(value.group(1)) if value else "",
                       html.unescape(" ".join(label.split())),
                       bool(re.search(r"(?i)\bselected\b", option))))
    return result

def post(session, form, action):
    data = dict(form)
    data["SubmitAction"] = action
    if action == "filedownload_ICAL":
        data["ApplicationName"] = ICAL_APP
    response = session.post(URL, data=data, timeout=60)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    schedule = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    pending = [(s, seg) for s in schedule["streets"] for seg in s["segments"]
               if not cache.get(json.dumps([s["name"], s["district"], candidates(seg)], ensure_ascii=False))]
    print("UNRESOLVED", len(pending), "PROBES", min(args.limit, 5, len(pending)), flush=True)

    for street, segment in pending[:min(args.limit, 5)]:
        print(f"\\nADDRESS {street['name']!r} {street.get('district')!r} zips={street.get('zips')}", flush=True)
        numbers = candidates(segment)
        print("CANDIDATES", numbers, "SEGMENT", json.dumps(segment, ensure_ascii=False), flush=True)
        for number in numbers:
            try:
                ics, page = fetch_ics(street["name"], number)
                plain = html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))
                message = re.sub(r"\\s+", " ", plain).strip()
                dates = sperr_dates(ics, street.get("zips", [])) if ics else None
                choices = offered(page, segment)
                print("CANDIDATE_RESULT", number,
                      "ical", bool(ics), "dates", dates,
                      "other_location", "anderer passender Standort" in message,
                      "no_bins", "keine Behälter angemeldet" in message,
                      "offered", choices[:10],
                      "message", message[:220], flush=True)
                if dates:
                    break
            except Exception as exc:
                print("CANDIDATE_ERROR", number, repr(exc), flush=True)

if __name__ == "__main__":
    main()
