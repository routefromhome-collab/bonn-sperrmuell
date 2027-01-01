"""Inspect a valid iCal response rejected by the current date parser."""
from __future__ import annotations
import json,re
from .portal import SCHEDULE,CACHE,candidates,fetch_ics,sperr_dates,YEAR

def main():
    schedule=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache=json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    names=["Berliner Platz","Am Marthashof","Auf dem Grendt","Brüser Damm"]
    for name in names:
        st=next((x for x in schedule["streets"] if x["name"]==name),None)
        if not st: continue
        for seg in st["segments"]:
            nums=candidates(seg)
            key=json.dumps([st["name"],st["district"],nums],ensure_ascii=False)
            if cache.get(key): continue
            number=nums[0]
            ics,page=fetch_ics(name,number)
            print("ICAL_TEST",name,st["district"],"zip",st.get("zips"),"segment",seg,
                  "candidates",nums,"cache",cache.get(key),"ics",bool(ics),flush=True)
            if not ics: continue
            print("ICAL_PARSE",name,"YEAR",YEAR,"dates",sperr_dates(ics,st.get("zips",[])),
                  "raw_start",repr(ics[:1200]),flush=True)
            events=re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT",re.sub(r"\r?\n[ \t]","",ics),re.S)
            for ev in events[:30]:
                summary=re.search(r"^SUMMARY[^:]*:(.*)$",ev,re.M)
                location=re.search(r"^LOCATION[^:]*:(.*)$",ev,re.M)
                dt=re.search(r"^DTSTART[^:]*:(.*)$",ev,re.M)
                print("ICAL_EVENT",name,"summary",summary.group(1) if summary else None,
                      "location",location.group(1) if location else None,
                      "start",dt.group(1) if dt else None,flush=True)
            break

if __name__=="__main__":
    main()
