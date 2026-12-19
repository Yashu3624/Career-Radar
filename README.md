# Career Radar
Setup (≈15 min, free):
1. Create a **private** GitHub repo, push this folder. Settings → Actions → allow workflows (read/write permission).
2. Actions → refresh-jobs → Run workflow. Check it succeeds and `data/jobs.json` appears. After that it runs every 30 min.
3. Cloudflare Pages → Connect to the repo (no build command, output dir `/`). You get an https://*.pages.dev link.
4. Cloudflare Zero Trust → Access → Applications → protect that domain with "email = your email" (free up to 50 users).
5. Open the link on your phone → Share/Menu → Add to Home Screen.
6. In the browser console run: localStorage.setItem("radar-actions","https://github.com/<you>/<repo>/actions/workflows/refresh.yml") to wire the "Run refresh now" button.
Edit `companies.json` to add boards (slug = the part in boards.greenhouse.io/<slug>, jobs.lever.co/<slug>, jobs.ashbyhq.com/<slug>).
