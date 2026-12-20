# NLB lottery updater (one repo, all lotteries)

Every 5 minutes a single GitHub Actions job checks nlb.lk for new draws of every
lottery and writes only *new* draws to Firestore (`NLB_Results_All/...`).
The Firestore layout (collection names, document ids, field names) is the same
as your old per-lottery repos, so the Flutter app needs no changes.

Lotteries: `mahajana-sampatha`, `govisetha`, `mega-power`, `dhana-nidhanaya`,
`suba-dawasak`, `handahana`, `nlb-jaya`, `ada-sampatha`, `ayubo`  (`python -m nlb_updater --list`).

## Firestore cost (free tier: 50k reads / 20k writes per day)

| Situation | Reads | Writes |
|---|---|---|
| Per lottery, per run, nothing new | 1 (ordered `limit(1)` query) | 0 |
| Per new draw | 0 | 1 (`create()`, never overwrites) |
| Whole repo, 288 runs/day, nothing new | ~2,300 (about 5% of quota) | 0 |

No "does it exist?" reads and no collection scans. Govisetha's summary document is
updated with `Increment`/`ArrayUnion` (1 write, no read).

## Setup

1. Create a new GitHub repo and push these files.
2. Repo **Settings → Secrets and variables → Actions → New secret**:
   `FIREBASE_SERVICE_ACCOUNT_JSON` (or `FIREBASE_CREDENTIALS`) = the full service-account JSON (raw or base64).
   Nothing is written to disk.
3. **One-time migration** (Mega Power stored `draw_number` only as a string, so its
   latest draw could only be found by reading the whole collection):
   ```bash
   pip install -r requirements.txt
   export GOOGLE_APPLICATION_CREDENTIALS=serviceAccountKey.json
   python scripts/backfill_draw_number_int.py mega-power            # preview
   python scripts/backfill_draw_number_int.py mega-power --apply
   # optionally the same for govisetha and mahajana-sampatha if the updater warns
   ```
   If you skip this the updater still works but prints a warning and scans the
   whole collection every run.
4. **Verify the parsers against your existing data** (read-only, 1 read + 1 page
   per lottery): `python -m nlb_updater --verify`. Every line should say `OK`.
5. Run the workflow once manually (**Actions → NLB Auto Update → Run
   workflow**, tick *dry run*), check the log, then let the schedule take over.
6. Disable the 9 old repos' workflows.

## Commands

```bash
python -m nlb_updater                      # all lotteries
python -m nlb_updater --only govisetha,nlb-jaya
python -m nlb_updater --dry-run            # reads Firestore, never writes
python -m nlb_updater --verify             # compare latest stored draw with the site
```

Settings (env vars, all optional): `MAX_NEW_DRAWS_PER_RUN` (10), `REQUIRE_DATE`
(1 = never upload a draw without a draw date), `FIRST_DRAW_<KEY>` (only for an
empty collection, e.g. `FIRST_DRAW_SUBA_DAWASAK=1`), `ENABLE_SELENIUM` (0).

## How failures show up

* A lottery that errors does not stop the others.
* The job fails (GitHub emails you) on a real error, or when nlb.lk is unreachable
  for *every* lottery. A single flaky page is a yellow warning only.
* "Page mentions the draw but numbers could not be parsed" and "no draw date found"
  are warnings: they mean the site layout changed.

## Selenium (off by default)

nlb.lk's JavaScript cookie challenge is solved with plain `requests`, so Chrome is
normally not needed. If a page truly needs JavaScript, create a repository
**variable** `ENABLE_SELENIUM` = `1`; Chrome is then used only for pages that
mention the draw but cannot be parsed, capped at 3 per run.

## Adding a lottery

Copy a module in `nlb_updater/lotteries/` (`suba_dawasak.py` is a good template for
text pages), set `key/slug/name/firestore_doc/firestore_sub`, implement `doc_id()`
and `parse()`, and add the class to `nlb_updater/lotteries/__init__.py`.

## GitHub Actions minutes

Public repos: free and unlimited. Private repos get 2,000 free minutes/month; a
5-minute schedule needs far more than that (~1 min per run), so either make the
repo public (the credentials stay in Secrets) or lower the cron frequency.
Scheduled workflows can run a few minutes late, and GitHub disables them in public
repos after 60 days without repo activity.
