"""Read-only diagnostic for the Bonn portal's dependent address fields."""
from __future__ import annotations
import argparse, csv, html, io, json, re
import requests
from urllib.parse import urljoin
from .portal import URL, YEAR, ICAL_APP, SCHEDULE, CACHE, candidates, fetch_ics, sperr_dates, offered, hidden_inputs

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
    print("DIAG_REVISION", "inspect-ajax-request-implementation-v4", flush=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    schedule = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    pending = [(s, seg) for s in schedule["streets"] for seg in s["segments"]
               if not cache.get(json.dumps([s["name"], s["district"], candidates(seg)], ensure_ascii=False))]
    print("UNRESOLVED", len(pending), "PROBES", min(args.limit, 5, len(pending)), flush=True)
    # Inspect original 2026 source house-number ranges for unresolved street names.
    try:
        source=requests.get("https://opendata.bonn.de/sites/default/files/ABFUHRTERMINE2026OpenData.csv",timeout=60)
        source.raise_for_status()
        reader=csv.DictReader(io.StringIO(source.content.decode("utf-8-sig"),newline=""),delimiter=";")
        pending_names={st["name"] for st,sg in pending}
        raw_rows=[row for row in reader if (row.get("STOFFART") or "").strip().casefold()=="sperrmüll"
                  and (row.get("STRASSE1") or "").strip() in pending_names]
        no_ranges=sum(not (r.get("HNR_GE_AB") or r.get("HNR_UG_AB")) for r in raw_rows)
        print("SOURCE_RANGE_AUDIT","rows",len(raw_rows),"no_house_ranges",no_ranges,
              "samples",[{"street":r.get("STRASSE1"),"district":r.get("ORTSTEIL1"),
                          "zip":r.get("PLZ1"),"even":[r.get("HNR_GE_AB"),r.get("HNR_GE_BIS")],
                          "odd":[r.get("HNR_UG_AB"),r.get("HNR_UG_BIS")],
                          "note":r.get("STR_BEM1")} for r in raw_rows[:25]],flush=True)
    except Exception as exc:
        print("SOURCE_RANGE_AUDIT_ERROR",repr(exc),flush=True)

    # Inspect the portal's actual client-side event implementation once.
    session = requests.Session()
    initial = session.get(URL, params={"SubmitAction": "wasteDisposalServices",
                                       "InFrameMode": "TRUE"}, timeout=60)
    initial.raise_for_status()
    initial.encoding = "utf-8"
    sources = re.findall(r"""(?is)<script\b[^>]*src=["']([^"']+)["']""", initial.text)
    print("SCRIPT_SOURCES", sources[:20], flush=True)
    # Framework AJAX code may be injected inline or loaded from a non-AthScript file.
    inline_scripts = re.findall(r"(?is)<script\\b[^>]*>(.*?)</script>", initial.text)
    for i, block in enumerate(inline_scripts):
        for token in ("AthosCenter", "sendRequest", "XMLHttpRequest", "jQuery.ajax", "$.ajax", "SendItemSelected"):
            pos = block.find(token)
            if pos >= 0:
                print("INLINE_JS_MATCH", i, token, repr(block[max(0,pos-250):pos+1200]), flush=True)
    for source in sources[:20]:
        try:
            raw = session.get(urljoin(URL, html.unescape(source)), timeout=30).text
            for token in ("AthosCenter", "sendRequest", "XMLHttpRequest", "jQuery.ajax", "$.ajax", "SendItemSelected"):
                positions = [m.start() for m in re.finditer(re.escape(token), raw)]
                if positions:
                    print("EXTERNAL_JS_MATCH", source, token, positions[:8], flush=True)
                    for pos in positions[:2]:
                        print("EXTERNAL_JS_SNIP", source, token, repr(raw[max(0,pos-250):pos+1200]), flush=True)
        except Exception as exc:
            print("EXTERNAL_JS_SCAN_ERROR", source, repr(exc), flush=True)
    for source in sources[:20]:
        try:
            js_response = session.get(urljoin(URL, html.unescape(source)), timeout=30)
            js = js_response.text
            matches = [line.strip() for line in js.splitlines()
                       if re.search(r"(?i)data-htmlevent|ONPART|latestChangeId|AjaxOnPage|SubmitAction", line)]
            if matches:
                print("JS_SOURCE_MATCH", source, matches[:12], flush=True)
            if "AthScript" in source:
                for token in ("var AthosQuery", "AthosQuery.Ajax", "var addRequest", "var initParams", "reqParams", "var doCall", "parseResponse", "setValues"):
                    positions = [m.start() for m in re.finditer(re.escape(token), raw)]
                    print("AJAX_CORE_POS", token, positions[:12], flush=True)
                    for pos in positions[:2]:
                        print("AJAX_CORE", token, repr(raw[max(0,pos-700):pos+2600]), flush=True)
                for token in ("AthosCenter.prototype.sendRequest", "sendRequest = function", "sendRequest:function",
                              "XMLHttpRequest", "$.ajax", "jQuery.ajax", "ajaxSetup", "latestChangeId",
                              "AthosCenter.prototype", "function AthosCenter"):
                    positions = [m.start() for m in re.finditer(re.escape(token), js)]
                    print("JS_TOKEN_POSITIONS", token, positions[:20], flush=True)
                    for pos in positions[:3]:
                        print("JS_TARGET", token, repr(js[max(0,pos-350):pos+1100]), flush=True)
                for token in ("function SendItemSelected", "function EventHandler", "EventHandler.prototype.isAjaxOnPart",
                              "EventHandler.prototype", "data-submitaction", "AthosCenter.sendRequest",
                              "function AthosCenter", "submitGetJson", "SetSubmitIsPending", "preSubmit"):
                    pos = js.find(token)
                    if pos >= 0:
                        snippet = js[max(0, pos-500):pos+5000]
                        for chunk_no in range(0, len(snippet), 650):
                            print("JS_SNIPPET", token, chunk_no, snippet[chunk_no:chunk_no+650], flush=True)
        except Exception as exc:
            print("JS_SOURCE_ERROR", source, repr(exc), flush=True)

    # Positive control: an address already resolved by the existing production collector.
    good = next(((st,sg) for st in schedule["streets"] for sg in st["segments"]
                 if cache.get(json.dumps([st["name"], st["district"], candidates(sg)], ensure_ascii=False))), None)
    if good:
        st, sg = good
        good_key = json.dumps([st["name"], st["district"], candidates(sg)], ensure_ascii=False)
        print("POSITIVE_CONTROL", st["name"], st["district"], candidates(sg), cache.get(good_key), flush=True)
        for year in ("2027", "2026"):
            s = requests.Session()
            page=s.get(URL,params={"SubmitAction":"wasteDisposalServices","InFrameMode":"TRUE"},timeout=60)
            page.raise_for_status(); page.encoding="utf-8"
            fields=hidden_inputs(page.text)
            fields.update({"Ort":st["name"][0].upper(),"Zeitraum":f"Jahresübersicht {year}",
                           "SubmitAction":"CITYCHANGED","Ajax":"TRUE","AjaxOnPage":"false"})
            payload="&".join(f"{k}={str(v).replace('&','%26').replace('=','%3D')}" for k,v in fields.items())
            ar=s.post(urljoin(URL,"WasteManagementServlet"),data=payload.encode("utf-8"),
                      headers={"Content-Type":"text/plain; charset=UTF-8","X-Requested-With":"XMLHttpRequest",
                               "Referer":page.url},timeout=60)
            obj=json.loads(ar.text)["Response"]
            vals={x["name"]:x for x in obj.get("values",[])}
            exact=next((x["item"] for x in vals.get("Strasse",{}).get("items",[])
                        if norm(x["item"])==norm(st["name"])),None)
            if not exact:
                print("POSITIVE_CONTROL_NO_STREET",year,st["name"],flush=True); continue
            for number in candidates(sg)[:2]:
                form=dict(fields)
                form.update({"Strasse":exact,"Hausnummer":str(number),"Hausnummerzusatz":"",
                             "Focus":"Hausnummer","FocusPrev":"Strasse","SubmitAction":"forward",
                             "Ajax":"false","AjaxOnPage":"false"})
                fr=s.post(URL,data=form,timeout=60); fr.raise_for_status(); fr.encoding="utf-8"
                plain=html.unescape(re.sub(r"(?s)<[^>]+>"," ",fr.text))
                plain=re.sub(r"\s+"," ",plain).strip()
                print("POSITIVE_CONTROL_RESULT",year,st["name"],number,
                      "other_location","anderer passender Standort" in plain,
                      "has_house_input",bool(re.search(r"""(?i)<input\b[^>]*name=["']Hausnummer["']""",fr.text)),
                      "selected",[(v,l) for v,l,sel in select_options(fr.text,"Strasse") if sel],
                      "message",plain[:220],flush=True)
                if "anderer passender Standort" not in plain:
                    break

    # Reproduce the AJAX interaction and compare browser-style multipart form submission.
    if pending:
        street, segment = pending[0]
        requested = street["name"]
        number = candidates(segment)[0]
        for encoding in ("urlencoded", "multipart"):
            s = requests.Session()
            page = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
            page.raise_for_status(); page.encoding = "utf-8"
            fields = hidden_inputs(page.text)
            fields.update({"Ort": requested[0].upper(), "Zeitraum": f"Jahresübersicht {YEAR}",
                           "SubmitAction":"CITYCHANGED", "Ajax":"TRUE", "AjaxOnPage":"false"})
            payload = "&".join(f"{k}={str(v).replace('&','%26').replace('=','%3D')}" for k,v in fields.items())
            ar = s.post(urljoin(URL, "WasteManagementServlet"), data=payload.encode("utf-8"),
                        headers={"Content-Type":"text/plain; charset=UTF-8",
                                 "X-Requested-With":"XMLHttpRequest", "Referer":page.url}, timeout=60)
            ar.raise_for_status()
            response_obj = json.loads(ar.text)["Response"]
            returned = {item["name"]:item for item in response_obj.get("values", [])}
            fields.update({k:v.get("value","") for k,v in returned.items()})
            street_items = returned.get("Strasse",{}).get("items",[])
            exact = next((x["item"] for x in street_items if norm(x["item"]) == norm(requested)), None)
            print("AJAX_HEADERS", dict(ar.headers), "RESPONSE_COMMANDS",response_obj.get("commands"),
                  "HIDDEN_BEFORE",hidden_inputs(page.text),flush=True)
            print("AJAX_FORM_STATE",encoding,"street",repr(exact),"latestChangeId",fields.get("latestChangeId"),
                  "session_cookies",s.cookies.get_dict(),flush=True)
            if not exact:
                continue
            fields.update({"Strasse":exact,"Hausnummer":str(number),"Hausnummerzusatz":"",
                           "Focus":"Hausnummer","FocusPrev":"Strasse","SubmitAction":"forward",
                           "Ajax":"false","AjaxOnPage":"false"})
            if encoding == "multipart":
                multipart={k:(None,str(v)) for k,v in fields.items()}
                fr=s.post(URL,files=multipart,timeout=60)
            else:
                fr=s.post(URL,data=fields,timeout=60)
            fr.raise_for_status(); fr.encoding="utf-8"
            txt=html.unescape(re.sub(r"(?s)<[^>]+>"," ",fr.text))
            txt=re.sub(r"\s+"," ",txt).strip()
            print("AJAX_FORWARD_COMPARE",encoding,"status",fr.status_code,
                  "selected",[(v,l,sel) for v,l,sel in select_options(fr.text,"Strasse") if sel],
                  "houses",select_options(fr.text,"Hausnummernwahl")[:15],
                  "other_location","anderer passender Standort" in txt,
                  "message",txt[:450],flush=True)
            print("FORWARD_HIDDEN",encoding,hidden_inputs(fr.text),flush=True)
            print("FORWARD_CONTROLS",encoding,
                  "SELECTS",re.findall(r"(?is)<select\b[^>]*>.*?</select>",fr.text)[:8],
                  "INPUTS",re.findall(r"(?is)<input\b[^>]*>",fr.text)[:60],
                  "ACTIONS",re.findall(r"(?is)<(?:button|a)\b[^>]*>",fr.text)[:30],flush=True)
            for m in re.finditer(r"(?i)Standort|Hausnummer|anderer passender",fr.text):
                print("FORWARD_CONTEXT",encoding,repr(fr.text[max(0,m.start()-500):m.start()+900]),flush=True)
            if "anderer passender Standort" not in txt:
                fields.update(hidden_inputs(fr.text))
                fields["SubmitAction"]="filedownload_ICAL"; fields["ApplicationName"]=ICAL_APP
                ir=s.post(URL,data=fields,timeout=60); ir.raise_for_status()
                print("AJAX_ICAL",encoding,"YES" if "BEGIN:VCALENDAR" in ir.text else "NO",
                      repr(ir.text[:180]),flush=True)
    # Browser-like sequence: choose Ort (AJAX), then Strasse and submit forward.
    for street, segment in pending[:min(args.limit, 3)]:
        requested = street['name']
        number = candidates(segment)[0]
        print(f"\\nPROTOCOL_TEST {requested!r} {number}", flush=True)
        s = requests.Session()
        r = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
        r.raise_for_status(); r.encoding = "utf-8"
        form = hidden_inputs(r.text)
        form.update(Ort=requested[0].upper(), Zeitraum=f"Jahresübersicht {YEAR}")
        form["SubmitAction"] = "CITYCHANGED"
        r = s.post(URL, data=form, timeout=60)
        r.raise_for_status(); r.encoding = "utf-8"
        form.update(hidden_inputs(r.text))
        for field in ("Ort", "Strasse", "Hausnummer", "Hausnummernwahl"):
            tag = re.search(r"""(?is)<select\b(?=[^>]*\bname=["']"""+field+r"""["'])[^>]*>""", r.text)
            print("FIELD_TAG", field, tag.group(0)[:1200] if tag else "NOT_FOUND", flush=True)
        print("ALL_SELECT_TAGS", re.findall(r"(?is)<select\b[^>]*>", r.text), flush=True)
        print("ALL_INPUT_TAGS", re.findall(r"(?is)<input\b[^>]*>", r.text), flush=True)
        for tag in re.findall(r"(?is)<(?:label|div|span)\b[^>]*>[^<]*(?:Haus|Straße|Strasse|Ort)[^<]*</(?:label|div|span)>", r.text):
            print("ADDRESS_LABEL", tag[:500], flush=True)
        forms = re.findall(r"(?is)<form\b[^>]*>", r.text)
        print("FORM_TAGS", forms[:5], flush=True)
        print("INPUT_CONTROLS", re.findall(r"(?is)<input\b[^>]*>", r.text)[:35], flush=True)
        opts = select_options(r.text, "Strasse")
        exact = next((v for v, label, _ in opts if norm(v) == norm(requested) or norm(label) == norm(requested)), None)
        print("PROTOCOL_STREET_OPTION", repr(exact), "options", len(opts), flush=True)
        if exact is None:
            print("PROTOCOL_STOP street not found", flush=True); continue
        print("BEFORE_FORWARD_FORM", {k:form.get(k) for k in ("Ort","Strasse","Hausnummer","Hausnummerzusatz","Zeitraum","Focus","FocusPrev","ID","PageName","latestChangeId","SubmitAction","Ajax","AjaxOnPage","IsSubmitPage","IsLastPage")}, flush=True)
        for tag in re.findall(r"(?is)<(?:button|input|a)\b[^>]*>", r.text):
            if re.search(r"(?i)forward|suchen|submit", tag):
                print("ACTION_TAG", tag[:1000], flush=True)
        form.update(Strasse=exact, Hausnummer=str(number), Hausnummerzusatz="",
                    Focus="Hausnummer", FocusPrev="Strasse")

        form["SubmitAction"] = "forward"
        r = s.post(URL, data=form, timeout=60)
        r.raise_for_status(); r.encoding = "utf-8"
        form.update(hidden_inputs(r.text))
        plain = html.unescape(re.sub(r"(?s)<[^>]+>", " ", r.text))
        message = re.sub(r"\\s+", " ", plain).strip()
        houses = select_options(r.text, "Hausnummernwahl")
        selected = [x for x in select_options(r.text, "Strasse") if x[2]]
        print("PROTOCOL_FORWARD", "selected_street", selected[:2], "houses", houses[:12],
              "other_location", "anderer passender Standort" in message,
              "no_bins", "keine Behälter angemeldet" in message, "message", message[:300], flush=True)
        form["SubmitAction"] = "filedownload_ICAL"
        form["ApplicationName"] = ICAL_APP
        r = s.post(URL, data=form, timeout=60)
        r.raise_for_status()
        print("PROTOCOL_ICAL", "YES" if "BEGIN:VCALENDAR" in r.text else "NO", repr(r.text[:120]), flush=True)

    for street, segment in pending[:min(args.limit, 3)]:
        print(f"\\nADDRESS {street['name']!r} {street.get('district')!r} zips={street.get('zips')}", flush=True)
        excluded=set(segment.get("exclude", []))
        numbers=[]
        for parity in ("odd","even"):
            if parity in segment:
                lo,hi=segment[parity]
                lo=lo or (1 if parity=="odd" else 2)
                added=0
                for n in range(lo,lo+40,2):
                    if (hi is None or n<=hi) and str(n) not in excluded:
                        numbers.append(n); added+=1
                        if added>=10: break
        if not numbers: numbers=[1,3,5,7,9,11,13,15,17,19,2,4,6,8,10,12,14,16,18,20]
        print("EXPANDED_CANDIDATES", numbers, "SEGMENT", json.dumps(segment, ensure_ascii=False), flush=True)
        for number in numbers:
            try:
                ics, page = fetch_ics(street["name"], number)
                plain = html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))
                message = re.sub(r"\s+", " ", plain).strip()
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

    # Target unresolved segments whose CSV range starts at unusually high house numbers.
    high = [(st,sg) for st,sg in pending if max(candidates(sg), default=0) > 20]
    print("HIGH_NUMBER_SEGMENTS",len(high),flush=True)
    for st,sg in high[:8]:
        print("HIGH_NUMBER_TEST",st["name"],st.get("district"),candidates(sg),flush=True)
        for number in candidates(sg):
            try:
                ics,page=fetch_ics(st["name"],number)
                plain=html.unescape(re.sub(r"(?s)<[^>]+>"," ",page))
                msg=re.sub(r"\s+"," ",plain).strip()
                dates=sperr_dates(ics,st.get("zips",[])) if ics else None
                print("HIGH_NUMBER_RESULT",st["name"],number,"ical",bool(ics),"dates",dates,
                      "other_location","anderer passender Standort" in msg,"message",msg[:180],flush=True)
                if number == candidates(sg)[0]:
                    print("HIGH_NUMBER_HTML_SELECTS",re.findall(r"(?is)<select\b[^>]*>.*?</select>",page)[:12],flush=True)
                    print("HIGH_NUMBER_HTML_INPUTS",re.findall(r"(?is)<input\b[^>]*>",page)[:50],flush=True)
                    for token in ("keine Behälter angemeldet","angezeigten Liste","Hausnummer"):
                        pos=page.casefold().find(token.casefold())
                        if pos>=0: print("HIGH_NUMBER_HTML_CONTEXT",token,repr(page[max(0,pos-1200):pos+2500]),flush=True)
                if dates: break
            except Exception as exc:
                print("HIGH_NUMBER_ERROR",st["name"],number,repr(exc),flush=True)

if __name__ == "__main__":
    main()
