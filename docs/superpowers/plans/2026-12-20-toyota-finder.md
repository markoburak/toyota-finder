# Toyota Certified Finder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A daily GitHub Actions job that reads certified.toyota.ca, filters/ranks cars per a YAML config, and publishes a visual page (GitHub Pages) plus an optional summary email.

**Architecture:** Pure-Python pipeline: fetch (province search JSON + detail JSON embedded in `data-model` attributes) → normalize to `Car` dataclass → filter → score → label vs. previous state → render Jinja2 templates → write `site/index.html` and `data/state.json`. The workflow commits state and deploys `site/` via `actions/deploy-pages`.

**Tech Stack:** Python 3.12, requests, PyYAML, Jinja2, pytest. No browser.

**Spec:** `docs/superpowers/specs/2026-12-20-toyota-finder-design.md`

## Global Constraints

- Only certified.toyota.ca is fetched (plus image URLs it returns, loaded by the viewer's browser).
- ≤ 1 request/second, browser User-Agent, 3 retries with backoff.
- Province search page has no 400 cap (verified: QC 475, BC 577); one request per province is the full list.
- Prices/odometer are strings and may be decimal (`"41812.5"`) or empty → parse to float, drop cars with no price.
- Config defaults: ON, home M5V 3L9 (43.6426, -79.3871), 50 km, $25–35k, 2018–2023, RAV4 [RAV, RAH], Camry [CAM, CAH], top_n 5, more_n 20.
- Secrets only from env: `SMTP_USER`, `SMTP_PASS`, `EMAIL_TO`; email skipped when absent.
- The page deviates from the spec's `docs/` path: output goes to `site/` (deployed by Actions), so specs in `docs/` aren't published.

## Review Focus

- A detail page fails or lacks `detail` → car kept with search-level data, stock photo, no labels (test in Task 2).
- "Finance or lease promo price" text → no Off-lease badge (test in Task 4).
- First run with no `state.json` → no NEW badges everywhere? Decision: first run marks nothing NEW (test in Task 4).
- Model with 0 matches → section says "No matches today" (test in Task 5).
- Toyota fetch fails entirely → previous page kept with a failure banner; exit code non-zero so GitHub notifies (test in Task 6).

---

### Task 1: Config + models
**Files:** `finder/config.py`, `finder/models.py`, `config.yaml`, `requirements.txt`, `tests/test_config.py`
**Produces:** `load_config(path) -> Config` (dataclass, defaults above); `Car` dataclass: `vin, series, year:int, model_name, description, trim, hybrid:bool, drivetrain, km:float, price:float, dealer, city, lat, lon, distance_km, photo, photo_is_real:bool, photos:list, url, carfax, features_text, dealer_text, badges:list, score, deal_text`.
- [ ] Test: defaults load; series→model map; missing file raises.
- [ ] Implement; commit.

### Task 2: Fetch + parse
**Files:** `finder/fetch.py`, `tests/fixtures/search.html`, `tests/fixtures/detail.html`, `tests/test_fetch.py`
**Produces:** `extract_model(html, key) -> dict|None` (HTMLParser over `data-model`), `fetch_search(province) -> list[dict]`, `fetch_detail(vin) -> dict|None`, `to_car(result, detail, cfg) -> Car|None`.
- [ ] Test: fixture parse gives counts; decimal price; empty price → None; photo_is_real when a non-scene7 photo exists; missing detail → stock photo.
- [ ] Implement; commit.

### Task 3: Filter + score
**Files:** `finder/filter.py`, `finder/score.py`, `tests/test_filter.py`, `tests/test_score.py`
**Produces:** `haversine_km(a,b)`, `passes_basic(car,cfg)`, `safety_check(car,cfg) -> (keep:bool, badge:str|None)`, `score_model(cars_filtered, cars_all_series) -> None` (sets `score`, `deal_text`).
- Safety: blind spot from features text OR (series RAV/RAH/CAM/CAH year rules); RSA from features text OR year rule (RAV4 ≥2019, Camry ≥2021). Camry 2021+ LE/SE with no blind spot text → keep + "Ask dealer about blind spot".
- Score: least squares (numpy-free normal equations) on `[1, year, km/10k, hybrid, trim_tier]` when ≥25 listings; else fallback formula from spec.
- [ ] Tests: 2018 RAV4 dropped; 2020 Camry dropped; 2022 Camry LE w/o BSM → kept + badge; cheaper car with same features scores higher; fallback used for <25.
- [ ] Implement; commit.

### Task 4: Labels + state
**Files:** `finder/labels.py`, `finder/state.py`, `tests/test_labels.py`
**Produces:** `text_badges(text) -> list[str]`, `apply_history(cars, state, today) -> new_state`.
- [ ] Tests: off-lease phrases; finance/lease promo → none; "1 OWNER"; "Previous Rental"; NEW only when state non-empty; price drop badge "↓ $1,000"; unseen >14 days pruned.
- [ ] Implement; commit.

### Task 5: Render
**Files:** `finder/render.py`, `finder/templates/page.html.j2`, `finder/templates/email.html.j2`, `tests/test_render.py`
**Produces:** `render_page(sections, meta) -> str`, `render_email(sections, meta, page_url) -> (subject, html)`.
- [ ] Tests: top 5 cards + `<details>` with ≤20 rows; "No matches today"; failure banner shown when `meta.error`.
- [ ] Implement; commit.

### Task 6: Main + email + workflow + README
**Files:** `finder/main.py`, `finder/mailer.py`, `.github/workflows/daily.yml`, `README.md`, `tests/test_main.py`
- [ ] Test: fetch failure → writes banner page from last state, exit 1.
- [ ] Implement; run live locally; review page in browser; commit.
- [ ] Create public repo `markoburak/toyota-finder`, push, enable Pages (build_type=workflow), trigger run, verify page URL.
