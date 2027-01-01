import requests
from .portal import URL, YEAR, hidden_inputs


def probe(street, number):
    s = requests.Session()
    r = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
    r.encoding = "utf-8"
    form = hidden_inputs(r.text)
    form.update(Ort=street[0].upper(), Strasse=street, Hausnummer=str(number), Hausnummerzusatz="",
                Zeitraum=f"Jahresübersicht {YEAR}")
    pages = []
    for action in ("CITYCHANGED", "forward"):
        form["SubmitAction"] = action
        r = s.post(URL, data=form, timeout=60)
        r.encoding = "utf-8"
        pages.append(r.text)
    return pages
