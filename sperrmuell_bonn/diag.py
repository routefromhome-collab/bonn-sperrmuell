"""Read-only staged inspection of Bonn's dependent address form."""
from __future__ import annotations
import argparse, html, json, re
import requests
from .portal import URL, YEAR, ICAL_APP, SCHEDULE, CACHE, candidates, hidden_inputs

def norm(s: str) -> str:
    return " ".join(html.unescape(s).replace("\\xa0", " ").replace("\\u00a0", " ").split()).casefold()

def dump(stage: str, page: str) -> None:
    print(f"\\n--- {stage} ---", flush=True)
    for tag in re.findall(r"(?is)<select\\b[^>]*>.*?</select>", page):
        nm=re.search(r"""\\bname=["']([^"']+)""",tag,re.I)
        name=nm.group(1) if nm else "?"
        attrs=tag.split(">",1)[0]
        opts=[]
        for ot in re.findall(r"(?is)<option\\b[^>]*>.*?</option>",tag):
            vm=re.search(r"""\\bvalue=["']([^"']*)""",ot,re.I)
            lm=re.sub(r"(?is)^.*?>|<.*?$","",ot)
            sm=bool(re.search(r"\\bselected\\b",ot,re.I))
            opts.append((html.unescape(vm.group(1)) if vm else "",html.unescape(" ".join(lm.split())),sm))
        print("SELECT",name,"ATTR",attrs[:240],"COUNT",len(opts),"SELECTED",[x for x in opts if x[2]],"FIRST",opts[:8],flush=True)
    print("HIDDEN",hidden_inputs(page),flush=True)
    fields=[]
    for tag in re.findall(r"(?is)<input\\b[^>]*>",page):
        a=dict((k.lower(),html.unescape(v)) for k,v in re.findall(r"""([\\w-]+)=["']([^"']*)""",tag))
        fields.append({k:a.get(k) for k in ("type","name","value")})
    print("INPUTS",fields[:40],flush=True)

def post(s, form, action):
    data=dict(form); data["SubmitAction"]=action
    if action=="filedownload_ICAL": data["ApplicationName"]=ICAL_APP
    r=s.post(URL,data=data,timeout=60); r.raise_for_status(); r.encoding="utf-8"
    return r.text

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--limit",type=int,default=1)
    args=ap.parse_args()
    base=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache=json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    unresolved=[(s,g) for s in base["streets"] for g in s["segments"]
                if not cache.get(json.dumps([s["name"],s["district"],candidates(g)],ensure_ascii=False))]
    print("UNRESOLVED",len(unresolved),"PROBES",min(args.limit,len(unresolved)),flush=True)
    for street,seg in unresolved[:args.limit]:
        name=street["name"]; number=candidates(seg)[0]
        print("\\nADDRESS",repr(name),number,flush=True)
        s=requests.Session()
        r=s.get(URL,params={"SubmitAction":"wasteDisposalServices","InFrameMode":"TRUE"},timeout=60)
        r.raise_for_status(); r.encoding="utf-8"
        form=hidden_inputs(r.text)
        dump("GET",r.text)
        form.update(Ort=name[0].upper(),Zeitraum=f"Jahresübersicht {YEAR}")
        page=post(s,form,"CITYCHANGED"); dump("CITYCHANGED(letter)",page)
        form.update(hidden_inputs(page))
        # Match portal's canonical option value, not the CSV's whitespace.
        sel=re.search(r"""(?is)<select[^>]*name=["']Strasse["'].*?</select>""",page)
        canonical=None
        if sel:
            for tag in re.findall(r"(?is)<option\\b[^>]*>.*?</option>",sel.group(0)):
                vm=re.search(r"""\\bvalue=["']([^"']*)""",tag,re.I)
                label=re.sub(r"(?is)^.*?>|<.*?$","",tag)
                value=html.unescape(vm.group(1)) if vm else ""
                if norm(value)==norm(name) or norm(label)==norm(name):
                    canonical=value; break
        print("CANONICAL_STREET",repr(canonical),flush=True)
        if canonical is not None: form["Strasse"]=canonical
        form["Ort"]=name[0].upper()
        page=post(s,form,"CITYCHANGED"); dump("CITYCHANGED(street)",page)
        form.update(hidden_inputs(page))
        # Try the address selector exactly as rendered by the portal.
        hs=re.search(r"""(?is)<select[^>]*name=["']Hausnummernwahl["'].*?</select>""",page)
        choices=[]
        if hs:
            for tag in re.findall(r"(?is)<option\\b[^>]*>.*?</option>",hs.group(0)):
                vm=re.search(r"""\\bvalue=["']([^"']*)""",tag,re.I)
                if vm and vm.group(1): choices.append(html.unescape(vm.group(1)))
        print("HOUSE_CHOICES",choices[:40],flush=True)
        if choices:
            chosen=next((x for x in choices if re.match(rf"^{number}(?:\\D|$)",x)),choices[0])
            form["Hausnummernwahl"]=chosen
        else:
            form["Hausnummer"]=str(number)
        page=post(s,form,"forward"); dump("FORWARD",page)
        form.update(hidden_inputs(page))
        ical=post(s,form,"filedownload_ICAL")
        print("ICAL", "YES" if "BEGIN:VCALENDAR" in ical else "NO",
              "START",repr(ical[:500]),flush=True)
if __name__=="__main__": main()
