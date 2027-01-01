"""Диагностика: какой номер принимает портал для «единственного другого места»."""
import html, re
import requests
from .portal import URL, YEAR, ICAL_APP, hidden_inputs


def attempt(street, number, suffix=""):
    s = requests.Session()
    def call(method, **kw):
        r = s.request(method, URL, timeout=60, **kw); r.encoding = "utf-8"; return r.text
    form = hidden_inputs(call("GET", params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}))
    form.update(Ort=street[0].upper(), Strasse=street, Hausnummer=number, Hausnummerzusatz=suffix, Zeitraum=f"Jahresübersicht {YEAR}")
    for a in ("CITYCHANGED", "forward"):
        page = call("POST", data={**form, "SubmitAction": a})
    ics = call("POST", data={**form, "SubmitAction": "filedownload_ICAL", "ApplicationName": ICAL_APP})
    sel = re.search(r'(?is)<select[^>]*name="Hausnummernwahl".*?</select>', page)
    opts = [html.unescape(t) for t in re.findall(r'(?i)<option value="([^"]*)"', sel.group(0))] if sel else None
    print(street, repr(number), suffix, "ICS" if "BEGIN:VCALENDAR" in ics else "-",
          sorted(set(re.findall(r"LOCATION[^:]*:([^\r\n]*)", ics))), len(re.findall(r"SUMMARY[^:]*:\s*Sperrm", ics)),
          re.findall(r'informationItemsText_1">([^<]{0,60})', page), opts)


print("=====")
for st in ("Synagogenplatz", "Maria-Goeppert-Mayer-Str."):
    for n in ("", "0", "2", "9998", "9999"):
        attempt(st, n)
    attempt(st, "1", "a")
