# Toyota certified finder

Every morning this checks Toyota Canada's official certified used-vehicle site
([certified.toyota.ca](https://certified.toyota.ca)) and publishes a page with
the best matches for your search: the top 5 per model as photo cards, then up
to 20 more behind "Show more". It can also email you a short summary.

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
price/km/year formula. Each card says why, for example "≈ $1,400 below similar cars".

## Change your search

Edit [`config.yaml`](config.yaml) on GitHub (pencil icon) and commit. The page
rebuilds within a couple of minutes. You can set models, years, price, max km,
home location and distance, and the safety requirements.

To run it any time: **Actions** tab, then **Daily Toyota check**, then **Run workflow**.

## Morning email (optional)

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

## Run it on your computer

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m finder.main --no-email
```
Then open `site/index.html`.

## Notes

- Reads only certified.toyota.ca, one request per second. It never contacts
  dealers or fills in forms.
- If Toyota's site can't be read, the page keeps the last results with a red
  "update failed" banner, and GitHub emails you that the run failed.
- Prices exclude tax and fees. Listings can take up to 24 hours to disappear
  after a sale. Confirm with the dealer.
