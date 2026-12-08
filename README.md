# ATM Grandmasters

Local browse UI for the [Asia Trail Master Grandmaster Database](https://www.asiatrailmaster.com/grandmaster-database).

## Setup

```bash
pip install -r requirements.txt
python scripts/load_db.py
uvicorn app.main:app --reload --port 8000
```

Open http://127.0.0.1:8000

## Cloudflare Pages (static mock)

Exports SQLite → JSON and deploys a static site (client-side filters; no FastAPI on CF).

```bash
python scripts/export_cf_pages.py
npx wrangler pages deploy cf-dist --project-name atm-trail
```

## HK master runner DB (seed)

Separate SQLite registry (`data/hk_runners.db`) for Hong Kong athlete identity: `person`, `person_name_variant`, `source_account`, `identity_link`. Does **not** replace `grandmasters.db`.

```bash
# create schema + import public Google Sheets + hkrun Best-HK name/id lists
python scripts/import_hk_seed_all.py

# or step by step
python scripts/init_hk_db.py
python scripts/import_hk_gsheet_alltime.py   # sheet B (WA ids)
python scripts/import_hk_gsheet_sub3.py      # sheet A (name variants)
python scripts/import_hk_hkrun_public.py     # public Best-HK only (no Pro scrape)

# optional: demote weak DUV/RTS statuses on ATM DB to proposed_*
python scripts/demote_weak_atm_links.py
```

Importers are idempotent. Summary JSON: `data/hk_runners_summary.json`.
No UltraSignup/ITRA; no paid hkrun results.
