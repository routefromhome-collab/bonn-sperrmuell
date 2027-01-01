"""Focused test of Hausnummernwahl for Berliner Platz."""
from __future__ import annotations
import html,json,re,requests
from .portal import URL,SCHEDULE,CACHE,ICAL_APP,candidates,fetch_ics,offered,hidden_inputs,sperr_dates

def get_options(page):
    m=re.search(r'(?is)<select\b(?=[^>]*\bname=["\']Hausnummernwahl["\'])[^>]*>(.*?)</select>',page)
    if not m:return []
    out=[]
    for tag in re.findall(r'(?is)<option\b[^>]*>.*?</option>',m.group(1)):
        vm=re.search(r'(?i)\bvalue=["\']([^"\']*)',tag)
        if vm: out.append((html.unescape(vm.group(1)),html.unescape(re.sub(r'(?is)<.*?>','',tag)).strip()))
    return out

def main():
    schedule=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    st=next(x for x in schedule["streets"] if x["name"]=="Berliner Platz")
    seg=next(x for x in st["segments"] if "even" in x)
    number=2
    ics,page=fetch_ics(st["name"],number)
    print("DIAG_SEGMENT",st,seg,flush=True)
    print("DIAG_FETCH","ical",bool(ics),"offered",offered(page,seg),"raw_options",get_options(page),flush=True)
    print("DIAG_SELECT_TAG",re.findall(r"(?is)<select\b[^>]*>.*?</select>",page)[-1][:6000],flush=True)

    s=requests.Session()
    r=s.get(URL,params={"SubmitAction":"wasteDisposalServices","InFrameMode":"TRUE"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"
    form=hidden_inputs(r.text)
    form.update({"Ort":"B","Strasse":"Berliner Platz","Hausnummer":"2","Hausnummerzusatz":"",
                 "Zeitraum":"Jahresübersicht 2027"})
    r=s.post(URL,data={**form,"SubmitAction":"CITYCHANGED"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"; form.update(hidden_inputs(r.text))
    r=s.post(URL,data={**form,"SubmitAction":"forward"},timeout=60)
    r.raise_for_status(); r.encoding="utf-8"; form.update(hidden_inputs(r.text))
    opts=get_options(r.text)
    print("DIAG_BEFORE_CHOICE","options",opts,"hidden",form,flush=True)
    for value,label in opts:
        if value.strip()=="2":
            form.update({"Ort":"B","Strasse":"Berliner Platz","Hausnummer":"",
                         "Hausnummerzusatz":"","Hausnummernwahl":value,
                         "SubmitAction":"forward","Ajax":"false","AjaxOnPage":"false"})
            r=s.post(URL,data=form,timeout=60)
            r.raise_for_status(); r.encoding="utf-8"
            plain=html.unescape(re.sub(r"(?s)<[^>]+>"," ",r.text)); plain=re.sub(r"\s+"," ",plain).strip()
            print("DIAG_CHOICE_FORWARD","value",value,"message",plain[:700],
                  "selects",re.findall(r"(?is)<select\b[^>]*>",r.text),
                  "hidden",hidden_inputs(r.text),"has_ical","BEGIN:VCALENDAR" in r.text,flush=True)
            form.update(hidden_inputs(r.text))
            form.update({"Ort":"B","Strasse":"Berliner Platz","Hausnummer":"",
                         "Hausnummerzusatz":"","Hausnummernwahl":value,
                         "SubmitAction":"filedownload_ICAL","ApplicationName":ICAL_APP})
            ir=s.post(URL,data=form,timeout=60); ir.raise_for_status()
            print("DIAG_CHOICE_ICAL","yes","BEGIN:VCALENDAR" in ir.text,
                  "dates",sperr_dates(ir.text,st.get("zips",[])) if "BEGIN:VCALENDAR" in ir.text else None,
                  "body",repr(ir.text[:250]),flush=True)
            break

if __name__=="__main__":
    main()
