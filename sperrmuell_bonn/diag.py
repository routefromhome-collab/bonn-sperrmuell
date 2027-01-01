"""Read-only diagnostic that mirrors portal.fetch_ics exactly."""
from __future__ import annotations
import argparse, html, json, re
import requests
from .portal import URL, YEAR, SCHEDULE, CACHE, candidates, hidden_inputs

def inspect(label: str, response: requests.Response) -> None:
    page = response.text
    print(f"\n--- {label} ---", flush=True)
    print("HTTP", response.status_code, "URL", response.url,
          "TYPE", response.headers.get("Content-Type"), "BYTES", len(page), flush=True)
    title = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
    print("TITLE", re.sub(r"\s+", " ", title.group(1)).strip() if title else None, flush=True)
    for tag in re.findall(r"(?is)<select\b[^>]*>.*?</select>", page):
        nm = re.search(r"""(?i)\bname=["']([^"']+)""", tag)
        name = nm.group(1) if nm else "?"
        opts = []
        for ot in re.findall(r"(?is)<option\b[^>]*>.*?</option>", tag):
            vm = re.search(r"""(?i)\bvalue=["']([^"']*)""", ot)
            label = re.sub(r"(?is)^.*?>|<.*?$", "", ot)
            opts.append((html.unescape(vm.group(1)) if vm else "",
                         html.unescape(" ".join(label.split())),
                         bool(re.search(r"(?i)\bselected\b", ot))))
        print("SELECT", name, "COUNT", len(opts),
              "SELECTED", [x for x in opts if x[2]], "FIRST", opts[:8], flush=True)
    controls = []
    for tag in re.findall(r"(?is)<(?:input|button|select|textarea)\b[^>]*>", page):
        attrs = dict((k.lower(), html.unescape(v)) for k, v in
                     re.findall(r"""([\w:-]+)=["']([^"']*)""", tag))
        controls.append({k: attrs.get(k) for k in ("type", "name", "value", "id")})
    print("CONTROLS", controls[:60], flush=True)
    print("HIDDEN", hidden_inputs(page), flush=True)
    text = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", page)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    print("TEXT", text[:1000], flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1)
    args = ap.parse_args()
    base = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    unresolved = [(s, g) for s in base["streets"] for g in s["segments"]
                  if not cache.get(json.dumps([s["name"], s["district"], candidates(g)], ensure_ascii=False))]
    print("UNRESOLVED", len(unresolved), "PROBES", min(args.limit, len(unresolved)), flush=True)
    for street, seg in unresolved[:args.limit]:
        name = street["name"]
        number = candidates(seg)[0]
        print("\nADDRESS", repr(name), number, flush=True)
        s = requests.Session()
        r = s.get(URL, params={"SubmitAction": "wasteDisposalServices", "InFrameMode": "TRUE"}, timeout=60)
        r.raise_for_status()
        r.encoding = "utf-8"
        inspect("GET", r)
        form = hidden_inputs(r.text)
        form.update(Ort=name[0].upper(), Strasse=name, Hausnummer=str(number),
                    Hausnummerzusatz="", Zeitraum=f"Jahresübersicht {YEAR}")
        for action in ("CITYCHANGED", "forward", "filedownload_ICAL"):
            form["SubmitAction"] = action
            r = s.post(URL, data=form, timeout=60)
            r.raise_for_status()
            r.encoding = "utf-8"
            inspect(action, r)
            if action == "filedownload_ICAL":
                print("ICAL_CONTENT", "YES" if "BEGIN:VCALENDAR" in r.text else "NO",
                      repr(r.text[:350]), flush=True)
            form.update(hidden_inputs(r.text))
if __name__ == "__main__":
    main()
