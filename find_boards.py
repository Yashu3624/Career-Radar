#!/usr/bin/env python3
"""Discover which public job boards companies use and keep only boards with jobs in India.
Names come from the NAMES env var (comma separated) or, if empty, candidates.txt (one per line)."""
import os, re, json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).parent
F, PF, CF = ROOT/"companies.json", ROOT/"probed.json", ROOT/"candidates.txt"
UA = {"User-Agent": "CareerRadar/1.0 (personal job tracker)"}
INDIA = re.compile(r"india|bengaluru|bangalore|hyderabad|pune|chennai|gurgaon|gurugram|noida|mumbai|delhi|kolkata|ahmedabad|kochi|coimbatore|thiruvananthapuram|jaipur|indore", re.I)
INDIA_ONLY = os.environ.get("INDIA_ONLY", "1") != "0"
def sr_loc(x):
    l = x.get("location") or {}; c = str(l.get("country", ""))
    return f"{l.get('city','')} {'India' if c.lower()=='in' else c}"
PROBE = {
 "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs", lambda d: [(x.get("location") or {}).get("name") or "-" for x in d.get("jobs", [])]),
 "lever": ("https://api.lever.co/v0/postings/{}?mode=json", lambda d: [((x.get("categories") or {}).get("location") or "")+" "+" ".join((x.get("categories") or {}).get("allLocations") or []) or "-" for x in d] if isinstance(d, list) else []),
 "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{}", lambda d: [(x.get("location") or "")+" "+" ".join(s.get("location","") for s in x.get("secondaryLocations") or [] if isinstance(s, dict)) or "-" for x in d.get("jobs", [])]),
 "workable": ("https://apply.workable.com/api/v1/widget/accounts/{}", lambda d: [f"{x.get('city','')} {x.get('state','')} {x.get('country','')}" for x in d.get("jobs", [])]),
 "recruitee": ("https://{}.recruitee.com/api/offers/", lambda d: [x.get("location") or "-" for x in d.get("offers", [])]),
 "smartrecruiters": ("https://api.smartrecruiters.com/v1/companies/{}/postings?limit=100", lambda d: [sr_loc(x) for x in d.get("content", [])]),
}
def variants(name):
    w = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    return [v for v in dict.fromkeys(["".join(w), "-".join(w), w[0] if w else "", "".join(w)+"hq", "".join(w)+"inc"]) if v]
def probe(src, slug):
    url, fn = PROBE[src]
    try:
        with urllib.request.urlopen(urllib.request.Request(url.format(slug), headers=UA), timeout=20) as r: return fn(json.load(r))
    except Exception: return []
def find(name):
    other = None
    for src in PROBE:
        for v in variants(name):
            locs = probe(src, v)
            if not locs: continue
            india = sum(bool(INDIA.search(l)) for l in locs)
            if india or not INDIA_ONLY: return name, "found", src, v, len(locs), india
            other = (src, v, len(locs))
    return (name, "noindia", *other, 0) if other else (name, "none")
def main():
    explicit = [n.strip() for n in os.environ.get("NAMES", "").split(",") if n.strip()]
    probed = json.loads(PF.read_text()) if PF.exists() else {}
    if explicit: names = explicit
    else:
        names = [l.strip() for l in CF.read_text().splitlines() if l.strip() and not l.startswith("#")] if CF.exists() else []
        names = [n for n in names if n not in probed or os.environ.get("FORCE") == "1"]
    print(f"Checking {len(names)} companies...")
    with ThreadPoolExecutor(12) as ex: results = list(ex.map(find, names))
    cfg = json.loads(F.read_text()); added = 0
    for r in results:
        name, status = r[0], r[1]
        if status == "found":
            _, _, src, slug, total, india = r; cfg.setdefault(src, [])
            if slug in cfg[src]: print(f"ALREADY THERE: {name} -> {src}:{slug}"); probed[name] = f"{src}:{slug}"
            else: cfg[src].append(slug); added += 1; probed[name] = f"{src}:{slug}"; print(f"ADDED: {name} -> {src}:{slug} ({india} India jobs of {total})")
        elif status == "noindia": print(f"SKIPPED (no India jobs): {name} -> {r[2]}:{r[3]}"); probed[name] = "no India jobs"
        else: print(f"NOT FOUND: {name}"); probed[name] = "not found"
    F.write_text(json.dumps(cfg, indent=1)); PF.write_text(json.dumps(probed, indent=1))
    print(f"Done. {added} boards added.")
if __name__ == "__main__": main()
