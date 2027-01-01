"""Диагностика: почему портал не отдал даты для части участков. Ничего не меняет."""
import html, json, random, re, time
import requests
from .portal import CACHE, SCHEDULE, URL, ICAL_APP, YEAR, candidates, hidden_inputs


def text(page):
    page = re.sub(r"(?s)<(script|style|select|head)\b.*?</\1>", " ", page)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def probe(street, number):
    s = requests.Session()
    r = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
    r.encoding = "utf-8"
    form = hidden_inputs(r.text)
    form.update(Ort=street[0].upper(), Strasse=street, Hausnummer=str(number), Hausnummerzusatz="",
                Zeitraum=f"Jahresübersicht {YEAR}")
    pages = []
    for action in ("CITYCHANGED", "forward", "filedownload_ICAL"):
        form["SubmitAction"] = action
        if action == "filedownload_ICAL":
            form["ApplicationName"] = ICAL_APP
        r = s.post(URL, data=form, timeout=60)
        r.encoding = "utf-8"
        pages.append(r.text)
    return pages


def main():
    base = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    miss = [(s, g) for s in base["streets"] for g in s["segments"]
            if not cache.get(json.dumps([s["name"], s["district"], candidates(g)], ensure_ascii=False))]
    random.seed(1)
    for street, seg in random.sample(miss, 12):
        print("=====", street["name"], street["zips"], seg.get("even"), seg.get("odd"))
        nums = candidates(seg)[:2]
        lo = (seg.get("odd") or seg.get("even"))[0] or 1
        nums += [lo + 6, lo + 20, lo + 50]
        for n in nums:
            p = probe(street["name"], n)
            last = p[-1]
            if "BEGIN:VCALENDAR" in last:
                zips = sorted(set(re.findall(r"LOCATION[^\r\n]*?(\d{5})", last)))
                sperr = re.findall(r"SUMMARY[^:]*:\s*Sperrm", last)
                print(n, "календарь", zips, "sperr:", len(sperr))
                break
            print(n, "нет календаря | forward:", text(p[1])[:400])
            time.sleep(0.5)


main()
