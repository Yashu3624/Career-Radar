#!/usr/bin/env python3
"""Career Radar fetcher: public Greenhouse/Lever/Ashby APIs -> data/jobs.json. Stdlib only."""
from concurrent.futures import ThreadPoolExecutor
import os, json, re, sys, hashlib, urllib.request, urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
JOBS, STATUS = ROOT/"data/jobs.json", ROOT/"data/status.json"
NA = "Not Disclosed"
MY_SKILLS = {  # alias -> canonical
 "java":"Java","python":"Python","c++":"C++","javascript":"JavaScript","typescript":"TypeScript","sql":"SQL",
 "spring boot":"Spring Boot","spring":"Spring Boot","node.js":"Node.js","nodejs":"Node.js","node":"Node.js",
 "rest":"REST APIs","graphql":"GraphQL","microservices":"Microservices","react":"React","redux":"Redux",
 "ai agents":"AI Agents","agentic":"AI Agents","mcp":"MCP","rag":"RAG","llm":"LLM","llms":"LLM",
 "prompt engineering":"Prompt Engineering","bedrock":"AWS Bedrock","pgvector":"pgvector","vector":"Vector Search",
 "aws":"AWS","postgresql":"PostgreSQL","postgres":"PostgreSQL","mysql":"MySQL","git":"Git","linux":"Linux",
 "ci/cd":"CI/CD","unit testing":"Unit Testing","data structures":"DSA","algorithms":"DSA","oop":"OOP","system design":"System Design"}
OTHER_SKILLS = ["go","golang","rust","kotlin","swift","c#",".net","ruby","rails","php","scala","kafka","kubernetes","docker",
 "terraform","azure","gcp","mongodb","redis","elasticsearch","spark","airflow","django","flask","fastapi","angular","vue","next.js",
 "snowflake","pytorch","tensorflow","langchain","machine learning","android","ios"]
ROLE_OK = re.compile(r"software|sde|backend|back-end|full.?stack|java|node|ai |ml |llm|generative|agent|platform|developer|engineer", re.I)
ROLE_BAD = re.compile(r"senior|sr\.? |lead\b|architect|distinguished|fellow|\b(iii|iv)\b|director|vp |vice president|head of|principal|staff|manager|intern\b|internship|unpaid|sales|recruiter|designer|analyst|qa |sdet|embedded|hardware|security engineer|devops|sre", re.I)
CITIES = ["hyderabad","bangalore","bengaluru","pune","chennai","gurgaon","gurugram","noida","mumbai"]
def _profile():
    f = ROOT/"profile.json"
    return json.loads(f.read_text()) if f.exists() else {}
P = _profile()
MY_SKILLS = P.get("skills", MY_SKILLS); OTHER_SKILLS = P.get("other_skills", OTHER_SKILLS); CITIES = P.get("preferred_cities", CITIES)
MAX_YEARS = P.get("max_years", 3)
EXC = P.get("strong_match_exception", {"max_years": 5, "min_matched_skills": 4, "min_match_ratio": 0.7})
def kw_re(words): return re.compile(r"(?<![a-z0-9])(?:"+"|".join(re.escape(w) for w in words)+r")(?![a-z0-9])", re.I) if words else re.compile(r"(?!x)x")
ROLE_OK = kw_re(P["role_keywords"]) if "role_keywords" in P else ROLE_OK
ROLE_BAD = kw_re(P["exclude_title_keywords"]) if "exclude_title_keywords" in P else ROLE_BAD
ROLE_CORE = kw_re(P.get("core_role_keywords", ["sde","software engineer","backend","full stack","java","node","ai","llm","generative","agent"]))
UA = {"User-Agent": "CareerRadar/1.0 (personal job tracker)"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
        return json.load(r)

def strip(html):
    import html as h
    t = re.sub(r"<[^>]+>", " ", h.unescape(html or ""))
    return re.sub(r"\s+", " ", h.unescape(t)).strip()

def clean_name(n): return re.sub(r"\s*(Job Board|Careers|Jobs)$", "", n.strip(), flags=re.I)
def pretty(slug): return slug.replace("-", " ").title()
DISP = {"gcp":"GCP","aws":"AWS","c#":"C#",".net":".NET","next.js":"Next.js","golang":"Go","go":"Go","ios":"iOS","fastapi":"FastAPI",
 "mongodb":"MongoDB","php":"PHP","pytorch":"PyTorch","tensorflow":"TensorFlow","langchain":"LangChain"}
def disp(k): return DISP.get(k, k.title())

def iso_ms(ms): return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat() if ms else NA

# ---- sources -> normalized dicts ----
def gh_salary(j):
    for r in j.get("pay_input_ranges") or []:
        if r.get("min_cents") is not None and r.get("max_cents") is not None:
            return f"{r.get('currency_type','')} {r['min_cents']//100:,} - {r['max_cents']//100:,}".strip()
    return NA
def greenhouse(slug):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true&pay_transparency=true")["jobs"]:
        yield dict(id=str(j["id"]), company=clean_name(j.get("company_name") or pretty(slug)), title=j["title"],
          location=(j.get("location") or {}).get("name") or NA, url=j["absolute_url"],
          desc=strip(j.get("content")), posted=j.get("first_published") or NA, salary=gh_salary(j), deadline=NA, workmode=None)
def lever(slug):
    for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        c = j.get("categories") or {}
        yield dict(id=j["id"], company=pretty(slug), title=j["text"], location=c.get("location") or NA, url=j["hostedUrl"],
          desc=j.get("descriptionPlain") or "", posted=iso_ms(j.get("createdAt")), salary=NA, deadline=NA,
          workmode=(j.get("workplaceType") or "").lower() or None)
def ashby(slug):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")["jobs"]:
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or NA
        yield dict(id=j["id"], company=pretty(slug), title=j["title"], location=j.get("location") or NA, url=j["jobUrl"],
          desc=j.get("descriptionPlain") or strip(j.get("descriptionHtml")), posted=j.get("publishedAt") or NA,
          salary=comp, deadline=NA, workmode=("remote" if j.get("isRemote") else None))
def workable(slug):
    d = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
    for j in d.get("jobs", []):
        loc = ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x) or NA
        yield dict(id=str(j.get("shortcode") or j.get("id")), company=d.get("name") or pretty(slug), title=j["title"], location=loc,
          url=j.get("url") or j.get("application_url"), desc=strip(j.get("description")), posted=j.get("published_on") or j.get("created_at") or NA,
          salary=NA, deadline=NA, workmode="remote" if j.get("telecommuting") else None)
def recruitee(slug):
    for j in get(f"https://{slug}.recruitee.com/api/offers/").get("offers", []):
        yield dict(id=str(j["id"]), company=j.get("company_name") or pretty(slug), title=j["title"], location=j.get("location") or NA,
          url=j.get("careers_url"), desc=strip((j.get("description") or "")+" "+(j.get("requirements") or "")),
          posted=j.get("published_at") or j.get("created_at") or NA, salary=NA, deadline=NA, workmode="remote" if j.get("remote") else None)
def smartrecruiters(slug):
    base = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    for j in get(base+"?limit=100").get("content", []):
        l = j.get("location") or {}
        if ROLE_BAD.search(j["name"]) or not ROLE_OK.search(j["name"]): continue
        if not (str(l.get("country","")).lower() == "in" or l.get("remote")): continue
        try: d = get(f"{base}/{j['id']}")
        except Exception: d = {}
        secs = (d.get("jobAd") or {}).get("sections") or {}
        text = " ".join((secs.get(k) or {}).get("text", "") for k in ("jobDescription", "qualifications", "additionalInformation"))
        yield dict(id=j["id"], company=(j.get("company") or {}).get("name") or pretty(slug), title=j["name"],
          location=", ".join(x for x in [l.get("city"), str(l.get("country","")).upper()] if x) or NA,
          url=d.get("postingUrl") or f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", desc=strip(text),
          posted=j.get("releasedDate") or NA, salary=NA, deadline=NA, workmode="remote" if l.get("remote") else None)
def adzuna(q):  # aggregator (covers many portals); needs free API key in env, runs once an hour
    i, k = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (i and k): return
    if datetime.now(timezone.utc).minute >= 30 and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch": return
    what, _, where = q.partition(",")
    url = "https://api.adzuna.com/v1/api/jobs/in/search/1?"+urllib.parse.urlencode(dict(app_id=i, app_key=k, what=what.strip(),
          where=where.strip(), results_per_page=50, max_days_old=7, sort_by="date"))
    for j in get(url).get("results", []):
        sal = NA
        if j.get("salary_min") and str(j.get("salary_is_predicted")) != "1":
            sal = f"INR {int(j['salary_min']):,} - {int(j.get('salary_max') or j['salary_min']):,}"
        yield dict(id=str(j["id"]), company=(j.get("company") or {}).get("display_name") or NA, title=j["title"],
          location=(j.get("location") or {}).get("display_name") or NA, url=j["redirect_url"], desc=strip(j.get("description")),
          posted=j.get("created") or NA, salary=sal, deadline=NA, workmode=None)
SOURCES = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable, "recruitee": recruitee,
           "smartrecruiters": smartrecruiters, "adzuna": adzuna}
NO_CLOSE = {"adzuna"}  # search results: absence does not mean the job closed
SRC_LABEL = {"adzuna": "Adzuna (job aggregator)"}

# ---- analysis ----
def find_skills(text, vocab):
    t = text.lower(); out = set()
    for k in vocab:
        if re.search(r"(?<![a-z0-9+#.])"+re.escape(k)+r"(?![a-z0-9+#])", t): out.add(k)
    return out

def parse_exp(text):
    best = None
    for m in re.finditer(r"(\d+)\s*(?:\+|-|–|to)?\s*(\d+)?\s*\+?\s*years?(?!\s*(?:ago|old))", text, re.I):
        lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else None
        if lo > 15: continue
        if best is None or lo > best[0]: best = (lo, hi)
    return best

def classify(j):
    loc, d = j["location"].lower(), j["desc"].lower()
    remote = (j["workmode"] == "remote") or "remote" in loc
    mode = "Remote" if remote else ("Hybrid" if re.search(r"\bhybrid\b", loc+" "+d[:3000]) else
           "On-site" if re.search(r"on-?site|in-office|work from office", d) else NA)
    india = "india" in loc or any(c in loc for c in CITIES) or (remote and "india" in loc)
    intl_ok = bool(re.search(r"visa sponsorship|relocation (assistance|support|package)|we sponsor", d))
    pref_city = next((c for c in CITIES if c in loc), None)
    return mode, india, intl_ok, pref_city, remote

def analyze(j):
    title = j["title"]
    if not ROLE_OK.search(title) or ROLE_BAD.search(title): return None
    mode, india, intl_ok, pref_city, remote = classify(j)
    if not (india or intl_ok): return None
    text = title+" "+j["desc"]
    split = re.split(r"preferred|nice to have|bonus|good to have|plus:", j["desc"], maxsplit=1, flags=re.I)
    req_text, pref_text = split[0], (split[1] if len(split) > 1 else "")
    req = find_skills(req_text, list(MY_SKILLS)+OTHER_SKILLS); pref = find_skills(pref_text, list(MY_SKILLS)+OTHER_SKILLS)
    mine_req = {MY_SKILLS[k] for k in req if k in MY_SKILLS}; mine_pref = {MY_SKILLS[k] for k in pref if k in MY_SKILLS}
    miss_req = sorted({disp(k) for k in req if k not in MY_SKILLS}); miss_pref = sorted({disp(k) for k in pref if k not in MY_SKILLS})
    n_req = len({MY_SKILLS.get(k,k) for k in req})
    skill = 40*(len(mine_req)/n_req) if n_req else 15  # unknown requirements: neutral-low
    skill += min(10, 2*len(mine_pref))
    exp = parse_exp(j["desc"]); exp_txt = NA; exp_pts = 12
    if exp:
        lo, hi = exp; exp_txt = f"{lo}-{hi} years" if hi else f"{lo}+ years"
        exp_pts = 20 if lo <= 1 else 16 if lo <= 2 else 11 if lo <= 3 else 5 if lo <= 5 else 0
    elif re.search(r"early career|new grad|associate|sde.?i\b|software engineer i\b|entry", title, re.I): exp_pts = 18
    role = 20 if ROLE_CORE.search(title) else 12
    loc_pts = 10 if pref_city or (remote and india) else 7 if india else 5 if intl_ok else 0
    score = round(min(100, skill+exp_pts+role+loc_pts))
    stretch = ""
    if exp and exp[0] > MAX_YEARS:
        ratio = len(mine_req)/n_req if n_req else 0
        if not (exp[0] <= EXC["max_years"] and len(mine_req) >= EXC["min_matched_skills"] and ratio >= EXC["min_match_ratio"]): return None
        stretch = f"stretch role: asks {exp_txt} but your skills match strongly"
    why = [stretch] if stretch else []
    if mine_req: why.append("matches required skills: "+", ".join(sorted(mine_req)))
    if exp and exp[0] <= 3: why.append(f"experience ask ({exp_txt}) fits")
    if pref_city: why.append(f"in preferred city ({pref_city.title()})")
    if remote: why.append("remote-friendly")
    if intl_ok and not india: why.append("mentions visa/relocation support")
    return dict(mode=mode, experience=exp_txt, req_skills=sorted({MY_SKILLS.get(k) or disp(k) for k in req}),
        matching=sorted(mine_req|mine_pref), missing_required=miss_req, missing_preferred=miss_pref,
        score=score, why="; ".join(why) or "Role title fits; few explicit skill signals in the description")

def band(s): return "Excellent" if s>=85 else "Strong" if s>=70 else "Potential" if s>=55 else "Low"
def key(j): return hashlib.sha1((j["company"].lower()+"|"+j["title"].lower()+"|"+j["location"].lower()).encode()).hexdigest()[:16]
def canon(u):
    p = urllib.parse.urlparse(u); return f"{p.netloc}{p.path}".rstrip("/").lower()

def run(sources=SOURCES, companies=None):
    now = datetime.now(timezone.utc).isoformat()
    companies = companies or json.loads((ROOT/"companies.json").read_text())
    db = json.loads(JOBS.read_text()) if JOBS.exists() else {}
    by_url = {canon(v["url"]): k for k, v in db.items()}
    errors, seen, seen_raw, new = [], set(), set(), 0
    def work(t):
        try: return t, list(sources[t[0]](t[1])), None
        except Exception as e: return t, None, str(e)[:120]
    tasks = [(s_, sl) for s_, sls in companies.items() for sl in sls]
    with ThreadPoolExecutor(16) as ex: fetched = list(ex.map(work, tasks))
    for (src, slug), raw, err in fetched:
        if err: errors.append({"source": src, "company": slug, "error": err}); continue
        for j in raw:
            rid = by_url.get(canon(j["url"])) or next((k for k, v in db.items() if v.get("dedupe")==key(j)), f"{src}:{slug}:{j['id']}")
            a = analyze(j)
            if not a: seen_raw.add(rid); continue
            seen.add(rid)
            if src in NO_CLOSE and rid in db and not db[rid].get("source","").startswith("Adzuna"): continue  # keep direct company link
            rec = dict(job_id=j["id"], company=j["company"], title=j["title"], location=j["location"], work_mode=a["mode"],
                experience=a["experience"], salary=j["salary"], posted=j["posted"], description=j["desc"][:6000],
                required_skills=a["req_skills"], matching_skills=a["matching"], missing_required=a["missing_required"],
                missing_preferred=a["missing_preferred"], score=a["score"], band=band(a["score"]), why=a["why"]+(" (aggregator listing: short description, check details on the posting)" if src in NO_CLOSE else ""),
                deadline=j["deadline"], url=j["url"], source=SRC_LABEL.get(src, src.title()+" (company board)"), dedupe=key(j))
            if rid in db: rec["first_seen"] = db[rid]["first_seen"]
            else: rec["first_seen"] = now; new += 1
            db[rid] = {**db.get(rid, {}), **rec, "closed": False, "closed_at": None, "hidden": False}
    ok_sources = {(e["source"], e["company"]) for e in errors}
    for rid in seen_raw:
        if rid in db: db[rid]["hidden"] = True
    for rid, v in db.items():  # mark closed only if its board was fetched successfully this run
        s, c = rid.split(":")[0], rid.split(":")[1]
        if s not in NO_CLOSE and rid not in seen and rid not in seen_raw and (s, c) not in ok_sources and not v.get("closed"):
            v["closed"], v["closed_at"] = True, now
    JOBS.parent.mkdir(exist_ok=True); JOBS.write_text(json.dumps(db, indent=1))
    st = dict(last_success=now, source_errors=errors, new_jobs=new, total=sum(not v.get("hidden") for v in db.values()), open=sum(not v["closed"] and not v.get("hidden") for v in db.values()),
              next_run_note="Scheduled every 30 minutes by GitHub Actions (best-effort timing)")
    STATUS.write_text(json.dumps(st, indent=1)); return st

if __name__ == "__main__":
    st = run(); print(json.dumps(st, indent=1))
    sys.exit(0 if len(st["source_errors"]) < sum(len(v) for v in json.loads((ROOT/"companies.json").read_text()).values()) else 1)
