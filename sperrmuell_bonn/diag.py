"""Read-only diagnostic for the Bonn portal's dependent address fields."""
from __future__ import annotations
import argparse, html, json, re
import requests
from .portal import URL, YEAR, ICAL_APP, SCHEDULE, CACHE, candidates, hidden_inputs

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
    print("UNRESOLVED", len(pending), "PROBES", min(args.limit, len(pending)), flush=True)

    for street, segment in pending[:args.limit]:
        requested = street["name"]
        number = candidates(segment)[0]
        print(f"\nADDRESS {requested!r} {number}", flush=True)
        session = requests.Session()
        response = session.get(URL, params={"SubmitAction": "wasteDisposalServices",
                                             "InFrameMode": "TRUE"}, timeout=60)
        response.raise_for_status()
        response.encoding = "utf-8"
        form = hidden_inputs(response.text)
        form.update(Zeitraum=f"Jahresübersicht {YEAR}")

        # Stage 1: choose only the first letter.
        form["Ort"] = requested[0].upper()
        response = post(session, form, "CITYCHANGED")
        page = response.text
        form.update(hidden_inputs(page))
        streets = select_options(page, "Strasse")
        exact = [(value, label, selected) for value, label, selected in streets
                 if norm(value) == norm(requested) or norm(label) == norm(requested)]
        select_tag = re.search(r"""(?is)<select\b[^>]*name=["']Strasse["'][^>]*>""", page)
        print("AFTER_LETTER", "street_options", len(streets), "exact", exact[:3],
              "select_tag", select_tag.group(0) if select_tag else None, flush=True)
        for select_name in ("Ort", "Strasse"):
            raw_select = re.search(rf"""(?is)<select\\b[^>]*name=["']{select_name}["'][^>]*>.*?</select>""", page)
            print("RAW_SELECT", select_name, raw_select.group(0)[:1800] if raw_select else None, flush=True)
        print("HIDDEN_AFTER_LETTER", json.dumps(form, ensure_ascii=False), flush=True)
        forms = re.findall(r"(?is)<form\\b[^>]*>", page)
        print("FORM_TAGS", forms[:5], flush=True)
        for tag in re.findall(r"""(?is)<select\b[^>]*name=["'](?:Ort|Strasse)["'][^>]*>""", page):
            print("SELECT_HANDLER", tag, flush=True)
        js_hits = [line.strip() for line in page.splitlines()
                   if re.search(r'(?i)Strasse|CITYCHANGED|forward|onchange', line)
                   and ("function" in line or "onchange" in line or "SubmitAction" in line)]
        print("JS_HANDLERS", js_hits[:30], flush=True)
        if not exact:
            print("STOP: requested street absent from portal list", flush=True)
            continue

        # Stage 2: the street select has no AJAX data-htmlevent handler.
        # Submit the selected street and house number together through normal forward.
        form["Strasse"] = exact[0][0]
        form["Hausnummer"] = str(number)
        form["Hausnummerzusatz"] = ""
        response = post(session, form, "forward")
        page = response.text
        form.update(hidden_inputs(page))
        plain = html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))
        message = re.sub(r"\\s+", " ", plain).strip()
        houses = select_options(page, "Hausnummernwahl")
        print("AFTER_FORWARD_DIRECT", "house_options", houses[:20],
              "other_location_message", "anderer passender Standort" in message,
              "no_bins_message", "keine Behälter angemeldet" in message,
              "text", message[:350], flush=True)

        response = post(session, form, "filedownload_ICAL")
        is_ical = "BEGIN:VCALENDAR" in response.text
        print("ICAL_DIRECT", "YES" if is_ical else "NO",
              "preview", repr(response.text[:180]), flush=True)

if __name__ == "__main__":
    main()
