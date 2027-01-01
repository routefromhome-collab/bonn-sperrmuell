"""Debug house-number choice filtering on Kölnstr. 602+."""
from __future__ import annotations
import html,json,re
from .portal import SCHEDULE,CACHE,candidates,fetch_ics,offered,sperr_dates

def main():
    schedule=json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache=json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    st=next(x for x in schedule["streets"] if x["name"]=="Kölnstr." and x["district"]=="Auerberg")
    seg=next(x for x in st["segments"] if x.get("even")==[602,None])
    nums=candidates(seg); key=json.dumps([st["name"],st["district"],nums],ensure_ascii=False)
    ics,page=fetch_ics(st["name"],nums[0])
    sm=re.search(r'(?is)<select[^>]*name="Hausnummernwahl".*?</select>',page)
    raw=re.findall(r'(?is)<option\b[^>]*>.*?</option>',sm.group(0)) if sm else []
    values=[]
    for tag in raw:
        m=re.search(r'(?i)\bvalue="([^"]*)"',tag)
        if m:
            v=html.unescape(m.group(1))
            if re.match(r"\s*60[0-9]",v): values.append((v,tag[:250]))
    print("KOELN_DIAG","segment",seg,"candidates",nums,"cache",cache.get(key),
          "ical",bool(ics),"dates",sperr_dates(ics,st.get("zips",[])) if ics else None,
          "select_found",bool(sm),"option_count",len(raw),"values_600",values,
          "offered",offered(page,seg),flush=True)
    print("SELECT_OPEN",sm.group(0)[:500] if sm else None,flush=True)
    print("SELECT_CLOSE",sm.group(0)[-1000:] if sm else None,flush=True)
    print("PAGE_END",page[-1200:],flush=True)

if __name__=="__main__":
    main()
