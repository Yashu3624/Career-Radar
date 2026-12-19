#!/usr/bin/env python3
"""Find which job boards a list of company names use, and add them to companies.json."""
import os, re, json, urllib.request
from pathlib import Path
F = Path(__file__).parent/"companies.json"
UA = {"User-Agent": "CareerRadar/1.0 (personal job tracker)"}
PROBE = {
 "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs", lambda d: len(d.get("jobs", []))),
 "lever": ("https://api.lever.co/v0/postings/{}?mode=json", lambda d: len(d) if isinstance(d, list) else 0),
 "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{}", lambda d: len(d.get("jobs", []))),
 "workable": ("https://apply.workable.com/api/v1/widget/accounts/{}", lambda d: len(d.get("jobs", []))),
 "recruitee": ("https://{}.recruitee.com/api/offers/", lambda d: len(d.get("offers", []))),
 "smartrecruiters": ("https://api.smartrecruiters.com/v1/companies/{}/postings?limit=1", lambda d: d.get("totalFound", 0)),
}
def variants(name):
    w = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    return list(dict.fromkeys(["".join(w), "-".join(w), w[0] if w else "", "".join(w)+"hq", "".join(w)+"inc"]))
def count(src, slug):
    url, fn = PROBE[src]
    try:
        with urllib.request.urlopen(urllib.request.Request(url.format(slug), headers=UA), timeout=20) as r: return fn(json.load(r))
    except Exception: return 0
cfg = json.loads(F.read_text())
for name in [n.strip() for n in os.environ.get("NAMES", "").split(",") if n.strip()]:
    hit = None
    for src in PROBE:
        for v in variants(name):
            if v and count(src, v) > 0: hit = (src, v); break
        if hit: break
    if not hit: print(f"NOT FOUND: {name} (no public board with open jobs under common names)"); continue
    src, v = hit; cfg.setdefault(src, [])
    if v not in cfg[src]: cfg[src].append(v); print(f"ADDED: {name} -> {src}:{v}")
    else: print(f"ALREADY THERE: {name} -> {src}:{v}")
F.write_text(json.dumps(cfg, indent=1))
