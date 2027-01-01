"""Focused read-only inspection of Bonn's alternative-house-number response."""
from __future__ import annotations
import html, json, re
from .portal import SCHEDULE, CACHE, candidates, fetch_ics, sperr_dates

def main():
    schedule=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache=json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    pending=[]
    for street in schedule["streets"]:
        for seg in street["segments"]:
            key=json.dumps([street["name"],street["district"],candidates(seg)],ensure_ascii=False)
            if not cache.get(key):
                pending.append((street,seg))
    print("UNRESOLVED_SEGMENTS",len(pending),flush=True)
    chosen=next(((s,g) for s,g in pending if s["name"]=="Gartenstr."),None)
    if chosen is None:
        chosen=next((x for x in pending if x[0]["name"]=="Kölnstr."),pending[0] if pending else None)
    if chosen is None:
        print("NO_PENDING_SEGMENT",flush=True); return
    street,seg=chosen
    number=candidates(seg)[0]
    ics,page=fetch_ics(street["name"],number)
    plain=html.unescape(re.sub(r"(?s)<[^>]+>"," ",page))
    plain=re.sub(r"\s+"," ",plain).strip()
    print("TEST_ADDRESS",street["name"],street["district"],number,"zip",street.get("zips"))
    print("RESULT","ical",bool(ics),"dates",sperr_dates(ics,street.get("zips",[])) if ics else None,
          "no_bins","keine Behälter angemeldet" in plain,
          "other_location","anderer passender Standort" in plain)
    selects=re.findall(r"(?is)<select\b[^>]*>.*?</select>",page)
    inputs=re.findall(r"(?is)<input\b[^>]*>",page)
    print("SELECT_COUNT",len(selects))
    for i,tag in enumerate(selects):
        print("SELECT",i,tag[:12000],flush=True)
    print("INPUTS",inputs[:100],flush=True)
    print("ALL_CONTROL_NAMES",re.findall(r"""(?i)(?:name|id)=["']([^"']+)""", " ".join(selects+inputs)),flush=True)
    for token in ("keine Behälter angemeldet","angezeigten Liste","Hausnummer"):
        pos=page.casefold().find(token.casefold())
        if pos>=0:
            print("HTML_CONTEXT",token,repr(page[max(0,pos-1800):pos+3500]),flush=True)
    print("PAGE_END",page[-5000:],flush=True)

if __name__=="__main__":
    main()
