"""Probe Hausnummernwahl options and submit one real portal choice."""
from __future__ import annotations
import html, json, re
import requests
from .portal import URL, SCHEDULE, CACHE, ICAL_APP, candidates, fetch_ics, offered, hidden_inputs, sperr_dates

def options(page):
    m=re.search(r'(?is)<select\b(?=[^>]*\bname=["\']Hausnummernwahl["\'])[^>]*>(.*?)</select>',page)
    if not m: return []
    out=[]
    for tag in re.findall(r'(?is)<option\b[^>]*>.*?</option>',m.group(1)):
        vm=re.search(r'(?i)\bvalue=["\']([^"\']*)',tag)
        if vm:
            value=html.unescape(vm.group(1))
            label=re.sub(r'(?is)<.*?>','',tag)
            out.append((value,html.unescape(label).strip()))
    return out

def main():
    schedule=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache=json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    pending=[]
    seen=set()
    for st in schedule["streets"]:
        for seg in st["segments"]:
            key=json.dumps([st["name"],st["district"],candidates(seg)],ensure_ascii=False)
            if not cache.get(key) and (st["name"],st["district"]) not in seen:
                pending.append((st,seg)); seen.add((st["name"],st["district"]))
    print("UNRESOLVED_UNIQUE_STREETS",len(pending),flush=True)
    found=None
    for st,seg in pending:
        num=candidates(seg)[0]
        try:
            ics,page=fetch_ics(st["name"],num)
            opts=options(page)
            choices=offered(page,seg)
            print("STREET_PROBE",st["name"],st["district"],"test",num,
                  "options",len(opts),"choices",choices[:8],
                  "sample",opts[:8],"tail",opts[-4:],flush=True)
            if choices and opts:
                target=choices[0][0]
                raw=next((v for v,l in opts if re.match(r'\s*'+str(target)+r'\b',v)),None)
                if raw:
                    found=(st,seg,num,raw,target,opts)
                    break
        except Exception as e:
            print("STREET_PROBE_ERROR",st["name"],repr(e),flush=True)
    if not found:
        print("NO_MATCHING_DROPDOWN_IN_ANY_UNRESOLVED_STREET",flush=True); return
    st,seg,num,raw,target,opts=found
    print("SELECT_TEST",st["name"],"typed",num,"dropdown_number",target,"dropdown_value",repr(raw),flush=True)
    s=requests.Session()
    r=s.get(URL,params={"SubmitAction":"wasteDisposalServices","InFrameMode":"TRUE"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"
    form=hidden_inputs(r.text)
    form.update({"Ort":st["name"][0].upper(),"Strasse":st["name"],"Hausnummer":str(num),
                 "Hausnummerzusatz":"","Zeitraum":"Jahresübersicht 2027"})
    r=s.post(URL,data={**form,"SubmitAction":"CITYCHANGED"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"; form.update(hidden_inputs(r.text))
    r=s.post(URL,data={**form,"SubmitAction":"forward"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"
    form.update(hidden_inputs(r.text))
    current=options(r.text)
    print("DROPDOWN_BEFORE_SELECT",len(current),current[:12],flush=True)
    form.update({"Ort":st["name"][0].upper(),"Strasse":st["name"],
                 "Hausnummer":"","Hausnummerzusatz":"","Hausnummernwahl":raw,
                 "SubmitAction":"forward","Ajax":"false","AjaxOnPage":"false"})
    r=s.post(URL,data=form,timeout=60)
    r.raise_for_status(); r.encoding="utf-8"
    plain=html.unescape(re.sub(r"(?s)<[^>]+>"," ",r.text)); plain=re.sub(r"\s+"," ",plain).strip()
    print("DROPDOWN_FORWARD_RESULT","status",r.status_code,"message",plain[:500],
          "has_calendar","BEGIN:VCALENDAR" in r.text,
          "selects",re.findall(r'(?is)<select\b[^>]*>',r.text),
          "hidden",hidden_inputs(r.text),flush=True)
    form.update(hidden_inputs(r.text))
    form.update({"Ort":st["name"][0].upper(),"Strasse":st["name"],
                 "Hausnummer":"","Hausnummerzusatz":"","Hausnummernwahl":raw,
                 "SubmitAction":"filedownload_ICAL","ApplicationName":ICAL_APP})
    ir=s.post(URL,data=form,timeout=60); ir.raise_for_status()
    print("DROPDOWN_ICAL","YES" if "BEGIN:VCALENDAR" in ir.text else "NO",
          "dates",sperr_dates(ir.text,st.get("zips",[])) if "BEGIN:VCALENDAR" in ir.text else None,
          "body",repr(ir.text[:250]),flush=True)

if __name__=="__main__":
    main()
