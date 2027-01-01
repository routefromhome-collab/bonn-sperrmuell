"""Диагностика: как пройти ответ «найдено только одно другое место»."""
import re
import requests
from .portal import URL, YEAR, ICAL_APP, hidden_inputs


def attempt(street, variant):
    s = requests.Session()
    def call(method, **kw):
        r = s.request(method, URL, timeout=60, **kw); r.encoding = "utf-8"; return r.text
    first = call("GET", params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"})
    form = hidden_inputs(first)
    form.update(Ort=street[0].upper(), Strasse=street, Hausnummer="1", Hausnummerzusatz="", Zeitraum=f"Jahresübersicht {YEAR}")
    for a in ("CITYCHANGED", "forward"):
        page = call("POST", data={**form, "SubmitAction": a})
    if variant >= 1:
        form.pop("Hausnummer"); form.pop("Hausnummerzusatz"); form["Hausnummernwahl"] = ""
    if variant >= 2:
        form.update(hidden_inputs(page)); form["Zeitraum"] = f"Jahresübersicht {YEAR}"
    page = call("POST", data={**form, "SubmitAction": "forward"})
    ics = call("POST", data={**form, "SubmitAction": "filedownload_ICAL", "ApplicationName": ICAL_APP})
    msg = re.findall(r'informationItemsText_1">([^<]*)', page)
    print(street, variant, "ICS" if "BEGIN:VCALENDAR" in ics else "-", sorted(set(re.findall(r"LOCATION[^:]*:([^\r\n]*)", ics))),
          len(re.findall(r"SUMMARY[^:]*:\s*Sperrm", ics)), msg)


print("=====")
for st in ("Synagogenplatz", "Kuhgasse"):
    for v in (0, 1, 2):
        attempt(st, v)
