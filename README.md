# Toyota certified finder

Every day around noon (Toronto time) this checks Toyota Canada's official certified used-vehicle site
([certified.toyota.ca](https://certified.toyota.ca)) and publishes a page with
the best matches for your search: the top 5 per model as photo cards, then up
to 20 more behind "Show more". After each run it sends
a push to your phone with new cars and price drops.

**Live page:** https://markoburak.github.io/toyota-finder/

No server, no AI, no cost: it runs on GitHub Actions and is hosted on GitHub Pages.

## What you get

- Real dealer photos when the listing has them, otherwise Toyota's stock image
  in the car's actual colour (marked "Stock photo").
- Price, km, year, trim, gas/hybrid, AWD/FWD, dealer, distance, a link to the
  listing and to its Carfax report.
- **New** for cars that weren't there on the last run, and **↓ $1,000** when a
  price drops.
- **Off-lease**, **1 owner** and **Ex-rental**, only when the dealer's
  description says so. Wording about lease *financing* is ignored.
- Your safety requirements: blind spot monitor and Road Sign Assist. The feature
  list is checked first, then model-year rules (RAV4 2019+ has both; Camry
  2018–2020 has no Road Sign Assist; a 2021+ Camry LE/SE without blind spot in
  its features is kept and marked "Ask dealer about blind spot").

### How "best" is ranked

For each model, the script estimates a fair price from **all** listings of that
model in the province (year, km, trim level, hybrid, AWD). A car's score is
mostly how far below that fair price it is. Lower km, newer year and a shorter
drive add a little. Models with fewer than 25 listings to compare use a simpler
price/km/year formula. Each card says why, for example "≈ $1,400 below similar cars"; gaps under
$1,000 read "About fair price".

## Change your search

On the page, open **Search settings**. You can add or remove models (any
Toyota series in the inventory, with counts), years, price, max km, max
distance, how much distance matters, powertrain, drive, the blind spot and
Road Sign Assist requirements, off-lease / 1 owner / real photos only, hide
ex-rentals, a single dealer, and sort. Results update instantly. Your settings are remembered
in your browser, and the page link carries them, so you can share a search.
Each model's header also has its own sort, which stays in your browser only.

- **Save as default** writes your settings to [`config.yaml`](config.yaml),
  which the daily run uses, and starts a fresh run.
- **Refresh from Toyota** fetches new data now. It takes about a minute.
- **Reset to default** goes back to what's in `config.yaml`.

Save and Refresh need a GitHub key, set up once per browser with **Connect
GitHub**:
1. Open https://github.com/settings/personal-access-tokens/new.
2. **Repository access**: Only select repositories, then this repository.
3. **Repository permissions**: Contents to Read and write, Actions to Read and write.
4. Generate it and paste it into the page.

The key is stored only in that browser's local storage and sent only to
GitHub. Visitors without a key can filter but can't save or refresh.

You can also edit `config.yaml` on GitHub by hand (pencil icon). Committing it
starts a run.

Far cars aren't hidden by default: each 10 km away counts like
`distance_cost_per_10km` dollars (default $200) in the ranking. Set
`max_distance_km` for a hard limit.

## Phone notifications (ntfy)

After every run you get a push on your phone: which matching cars are new or have dropped in price, or a short "nothing new" note. You also get an alert if the run fails. If a day passes with no push at all, the run was late or didn't happen.

1. Install the free **ntfy** app (iOS / Android).
2. Pick a long random topic name and save it as the repository secret `NTFY_TOPIC` (Settings → Secrets and variables → Actions).
3. In the app, tap **+** and subscribe to that same topic on `ntfy.sh`.

Anyone who knows the topic name can read the messages, so keep it random. Delete the secret to turn notifications off.

## Daily email (optional, off by default)

1. Turn on 2-step verification for your Google account, then create an app
   password at https://myaccount.google.com/apppasswords.
2. In this repository: **Settings**, then **Secrets and variables**, then
   **Actions**, then **New repository secret**. Add:
   - `SMTP_USER`: your Gmail address
   - `SMTP_PASS`: the 16-character app password
   - `EMAIL_TO` (optional): where to send it, if not to yourself

To turn it off, set `email: enabled: false` in `config.yaml` or delete the secrets.

## Make your own copy

1. Click **Use this template** (or fork), then make the repository public.
2. **Settings**, then **Pages**, then set **Source** to **GitHub Actions**.
3. Edit `config.yaml`, then run the workflow once from the **Actions** tab.
4. If that first run says "Branch main is not allowed to deploy", open **Settings**,
   then **Environments**, then **github-pages**, and allow the `main` branch.
5. Optional: add the `NTFY_TOPIC` secret for phone notifications (see above).

## Run it on your computer

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m finder.main --no-email
```
Then open `site/index.html`.

## Notes

- Reads only certified.toyota.ca, at most 4 requests per second. Each car's
  detail page is read once and cached in `data/details.json` (re-read after 30
  days), so a daily run reads the search page plus only new listings and takes
  about a minute. It never contacts dealers or fills in forms.
- If Toyota's site can't be read, the page keeps the last results with a red
  "update failed" banner, and you get a phone alert (and GitHub's own failure email).
- Prices exclude tax and fees. Listings can take up to 24 hours to disappear
  after a sale. Confirm with the dealer.
