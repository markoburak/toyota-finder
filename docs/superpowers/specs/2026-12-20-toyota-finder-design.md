# Toyota Certified Finder — Design

Date: 2026-12-20 · Status: draft for approval · Repo: `github.com/markoburak/toyota-finder`

## Intent

Mark is shopping to **buy** a certified used Toyota (currently RAV4 and Camry, 2018–2023, $25–35k, near Toronto). Today that means opening certified.toyota.ca and filtering by hand, or running a Claude-driven browser check. He wants it to run **on its own every morning, with no Claude**, and to get a **visual page** with the best options per model. Others should be able to reuse it with their own search.

Success: every morning there's a fresh page with the best 5 cars per model, up to 20 more behind a dropdown, real photos where they exist, and clear labels for what's new, what dropped in price, and what's off-lease. A short email points to it.

## Goals

- Read only Toyota Canada's official certified site (certified.toyota.ca).
- Search settings live in one config file you can edit in the browser: models, year range, price range, max km, home postal code / coordinates, max distance, safety-feature rules.
- Per model: top 5 ranked by a "good deal" score, then a "Show 20 more" dropdown (25 max), each car linked to its Toyota listing.
- Each car: photo (real dealer photo if any, else Toyota's stock image labelled "stock photo"), year, model, trim, gas/hybrid, FWD/AWD, km, price, dealer, city, distance, link, Carfax link.
- Badges: **NEW** (not in the last run), **↓ $X** (price dropped since the last run), **Off-lease**, **1 owner**, **Ex-rental** (the last three only when the dealer's description says so).
- Runs daily on GitHub Actions. The page is published on GitHub Pages. A morning email has the top pick per model and an "Open full list" button.
- Reusable: someone else can create their own copy from a template, edit the config, add two email secrets (or skip email), and turn on Pages.

## Non-goals

- No other sites (AutoTrader, CarGurus, dealer sites) and no reading Carfax. We only link to it.
- No contacting dealers, forms, or "check availability".
- No accounts, database, or server: state is one JSON file in the repo.
- No ranking boost for badges, for now (decided).

## Anti-goals (failure even if it "works")

- Silently missing cars, e.g. the site caps results and we never notice.
- Guessed labels: a car marked off-lease when the dealer only mentioned lease *financing*.
- A page that looks fine but is days stale because the run broke quietly.

## How the site works (recon, 2026-12-20)

- `https://certified.toyota.ca/en/search-results.ON.html` returns server-rendered HTML. The element `[data-cmp-is="searchResults"]` has a `data-model` attribute holding JSON, with `results` = every listing in the province (400 today). Filters on the site are applied in the browser to this list.
- Each result has `vin` (an opaque id), `seriesCode` (RAV, RAH, RAP, CAM, CAH, …), `modelYear`, `modelDescription`, `odometer`, `price`, `nameOfDealership`, `city`, `latitudeCoordinates`, `longitudeCoordinates`, `mainImageUrl`, `powertrain`, `exteriorColor`, `carfaxReportLink`.
- Detail page: `/en/vehicle-details.{vin}.html` has the same pattern, and its `data-model` JSON has `detail` with extra fields: `photos[]` (real photos are non-scene7 URLs; about 50% of RAV4/Camry listings have them), `description` (dealer free text, about 45%), `featureList`, `specifications`, `drivetrain`, `stockNumber`.
- **The 400 total is suspicious** (it may be a cap). The build must check this: compare against per-dealer pages or other provinces. If it is capped, fetch per dealer.

## Approaches considered

| | Runs on | Cost | Upkeep | Reuse | Chosen |
|---|---|---|---|---|---|
| **A. GitHub Actions + Pages** | GitHub cron | $0 (public repo) | none | "Use this template" | **Yes** |
| B. AWS EC2 | small VM + cron + nginx | ~$4–9/mo after credits | OS patching, security | hard | no |
| C. Windows Task Scheduler | Mark's PC | $0 | PC must be on | medium | fallback |

A was picked: free, nothing to maintain, phone-friendly link, easy to reuse. **Known risk:** Toyota may block GitHub's datacenter IPs. Test it first; if blocked, fall back to C (same script, output to a local HTML file and email).

## Design

**Language:** Python 3.12, with `requests` and the standard library (`json`, `html.parser` or a small regex on the attribute, `math`), plus `jinja2` for HTML, `pyyaml` for config, and stdlib `smtplib` for email. No headless browser.

**Files:**
```
config.yaml          # the only file a user edits
finder/fetch.py      # get search JSON + detail JSON, polite (1 req/s, retries, UA)
finder/filter.py     # config filters + distance + safety-feature rules
finder/score.py      # deal score
finder/labels.py     # NEW, price drop, Off-lease / 1 owner / Ex-rental from description
finder/render.py     # HTML page + email HTML (jinja2 templates in finder/templates/)
finder/main.py       # orchestrates, writes docs/index.html + data/state.json
data/state.json      # last run: vin -> {price, first_seen, last_seen}
.github/workflows/daily.yml
README.md            # how to reuse
tests/               # fixtures of saved HTML; tests for parse, filter, score, labels
```

**config.yaml (shape):**
```yaml
province: ON
home: { postal_code: "M5V 3L9", lat: 43.6426, lon: -79.3871 }
max_distance_km: 50
price: { min: 25000, max: 35000 }
max_km: 150000           # optional
years: { min: 2018, max: 2023 }
models:
  - name: RAV4
    series: [RAV, RAH]    # gas + hybrid (RAP plug-in optional)
  - name: Camry
    series: [CAM, CAH]
safety:
  require_blind_spot: true
  require_road_sign_assist: true
  mode: features_then_rules   # check featureList; if empty, use year rules below
  year_rules:
    RAV4:  { min_year_with_rsa: 2019 }
    Camry: { min_year_with_rsa: 2021, ask_dealer_bsm_trims: [LE, SE] }
top_n: 5
more_n: 20
email: { enabled: true, to: "you@example.com" }   # SMTP creds come from secrets
```
Distance uses the dealer coordinates already in the data (haversine). `home.lat/lon` is given directly so there's no geocoding call.

**Safety-feature check:** first look in the detail `featureList` / `specifications` text for "blind spot" and "road sign". If the feature list lacks them, apply the year rules from Mark's original instructions (RAV4 2019+ keep; Camry 2018–2020 drop; Camry 2021+ LE/SE without blind spot → keep with an "Ask dealer about blind spot" badge). Recon showed "blind spot" in all 134 RAV4/Camry feature lists but "road sign" in only 31. So for Road Sign Assist, the year rule is the main signal, and a featureList hit confirms it.

**Deal score (per model):**
1. Fair price: least-squares fit on **all** province listings of that model's series (not only the filtered ones, for more data): `price ~ year + km + hybrid + trim tier`, where trim tier is an ordinal from keywords (LE=0, XLE/SE=1, XSE/Limited/Trail/TRD/Woodland=2).
2. `deal = fair − price` (dollars below fair).
3. `score = deal/1000 − 0.5·(km/10,000 − median) + 0.5·(year − median) − 0.2·(distance/10)`. Weights are in code constants, documented.
4. If a model has fewer than 25 listings in the province, use a fallback: rank by `price + 0.08 $/km · km − 1500 · (year − min_year)`, lower is better.
5. Cards show the reason: "≈ $2,300 below similar cars" (or "good price for its km/year" in fallback mode).

**Labels from description** (case-insensitive, HTML stripped):
- Off-lease: `off[- ]lease`, `lease return`, `came off (a )?lease`, `previously leased`, `ex[- ]lease`. Never fires when the only match is inside `finance (or|/) lease`, `lease (rate|payment|promo|fee|price)`.
- 1 owner: `\b(1|one)[- ]owner\b`.
- Ex-rental: `(previous|daily|ex)[- ]?rental`, `rental (unit|vehicle)`.

**State and badges:** `data/state.json` is keyed by vin. NEW = vin absent last run. ↓ $X = price lower than last stored. Sold cars are dropped from state after 14 days unseen. The workflow commits `state.json` and `docs/index.html` back to the repo.

**Page (docs/index.html, static, no JS framework):** header with run time, search summary, and total matches. Per model: a grid of 5 cards (photo, badges, price, km, year/trim, dealer · city · distance, "≈ $X below similar", View on Toyota, Carfax). Then a `<details>` "Show N more" block with up to 20 compact rows (thumbnail, same fields, links). If a run failed, the page shows a red "Last update failed on <date>" banner and keeps the previous results. Mobile-first layout.

**Email:** sent via SMTP (Gmail app password). Secrets: `SMTP_USER`, `SMTP_PASS`, optional `EMAIL_TO`. Subject: `🚗 Toyota: N matches · 3 new · 1 price drop`. Body: the top pick per model as a small card plus an "Open full list" button to the Pages URL. If the secrets are absent, email is skipped.

**Workflow:** cron `0 11 * * *` (07:00 Toronto EDT / 06:00 EST) plus manual "Run workflow". Steps: checkout → setup-python → pip install → `python -m finder.main` → commit `docs/` and `data/` if changed → Pages deploys from `/docs` on main. If the run fails, GitHub emails the repo owner by default.

**Politeness:** about 1 request/second, a browser-like User-Agent, 3 retries with backoff, detail pages only for cars that pass the cheap filters.

## Setup notes

- The repo goes under the `markoburak` GitHub account (public, so Pages is free). The local `gh` login for markoburak lacks the `workflow` scope, so Mark needs to run `gh auth refresh -h github.com -u markoburak -s workflow` once before pushing the workflow file.
- Mark creates a Gmail app password and adds the secrets (Claude won't handle passwords).

## Left to the builder

- Exact regexes and weights (tune against today's data).
- How to verify the 400 cap (first build task).
- Template styling details.

## Addendum 2026-12-21: filters on the page

Decided with Mark:
- Distance no longer hides cars by default. Each 10 km counts like `distance_cost_per_10km` dollars (default $200) in the ranking. `max_distance_km` stays as an optional hard limit (0 = none).
- Whole cards and rows link to the listing; Carfax links stay separate.
- The daily run saves **every** certified car in the province (all models, years, prices) with precomputed: family (e.g. RAV4 = RAV4 + Hybrid + Plug-in), safety status (blind spot ok / Road Sign Assist ok / warning), deal ($ vs fair price fitted per family over all its listings, null when < 25 listings), badges, NEW and price drop. It's embedded in the page as JSON.
- The page has a filter panel: models (add/remove any series, with counts), years, price, max km, max distance, how much distance matters, powertrain, drive, blind spot and Road Sign Assist toggles, off-lease / 1 owner / real photos only, hide ex-rental, and sort. Changes apply instantly in the browser, are remembered in the browser, and are shareable via the link.
- **Save as default** commits the filters to `config.yaml` through the GitHub API (which also starts a run). **Refresh from Toyota** starts the workflow. Both use a fine-grained GitHub token that Mark creates (only this repo; Contents + Actions read/write) and pastes into the page once. It's stored in localStorage only. Visitors without a token can filter but not save or refresh.
- Home stays fixed from `config.yaml` for now.
- Cost: the daily run reads about 400 detail pages at 1 per second (~7 min).
