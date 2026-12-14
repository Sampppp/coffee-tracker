# Coffee Tracker

A PostgreSQL-backed catalog for single-origin coffee releases, package prices, availability, and roaster specialization. Each roaster gets a deterministic, versioned scraper adapter; LLM assistance can help author adapters, but scheduled extraction does not require an LLM.

## Quick start

Requires Python 3.11+ and PostgreSQL 14+.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
# Start PostgreSQL, then create the database or use the supplied Compose file.
docker compose up -d db
export DATABASE_URL='postgresql+psycopg://coffee:coffee@localhost:5432/coffee_tracker'
.venv/bin/coffee-tracker db-upgrade
.venv/bin/pytest
```

The environment does not automatically parse `.env`; export its values or load them through your shell/process manager.

## Add a roaster

```bash
coffee-tracker add-roaster \
  --name 'Example Roaster' \
  --website 'https://example.com' \
  --location 'Your City'
```

Create an adapter stub with `coffee-tracker new-scraper --roaster example-roaster`, then edit `scrapers/roasters/example_roaster.py`. Each adapter implements:

```python
class RoasterScraper:
    version = "1"

    def discover_product_urls(self) -> list[str]: ...
    def parse_product(self, page: ProductPage) -> RawCoffeeProduct: ...
```

Network access, throttling, raw-page archiving, validation, normalization, and database writes are shared framework responsibilities. Parsers cannot write to the database. Adapters can optionally override `parse_products(page)` to expand configurable process options into multiple distinct releases, as used for Warka Coffee.

## Commands

```bash
coffee-tracker list-scrapers
coffee-tracker new-scraper --roaster example-roaster
coffee-tracker scrape --roaster example-roaster --limit 5
coffee-tracker scrape --all
coffee-tracker export-site
coffee-tracker test-scraper --roaster example-roaster --fixture-dir tests/fixtures/example_roaster
coffee-tracker review list
coffee-tracker review export --output review-queue.csv
coffee-tracker review import review-queue.csv
coffee-tracker review approve 123
coffee-tracker query cheapest --variety gesha --base-process natural --additional-process co-ferment
coffee-tracker query specialization
```

All query vocabulary values use slugs such as `pink-bourbon` and `thermal-shock`. Add `--any-additional-process` to the cheapest query to remove the default co-ferment filter.

## Analytics dashboard

Launch the local Streamlit dashboard after starting PostgreSQL and exporting `DATABASE_URL`:

```bash
coffee-tracker dashboard
```

Open http://127.0.0.1:8501. Use `--host` and `--port` to change the bind address. The dashboard includes:

- Overview charts for origins, varieties, base processes, and additional processes, elevation-by-variety distributions, a process glossary, and secondary-process drill-downs with original process text.
- A flavor explorer using structured tasting-note tags, with selectable single-flavor or paired-flavor charts, origin/variety/process associations, any/all tag filters, and matching-coffee tables.
- A price explorer normalized per 250 g and per 18 g dose, with cost breakdowns by origin, variety, base process, secondary process, roast level, or roaster.
- An origin map, origin-process heatmap, regional breakdowns, and elevation ranges.
- Roaster specialization tables and metadata-completeness heatmaps.
- A searchable coffee browser with description keyword search, flavor-tag filters, current package prices, and product links.

Popularity counts use distinct releases rather than package variants. Price summaries first take each release's median normalized package price, preventing bag sizes and grinds from overweighting coffees with more variants. Sold-out prices are excluded by default in the price explorer. Unknown values remain unknown and can optionally appear in popularity charts. Data is cached for five minutes; use **Refresh database** after scraping or importing reviews.

## Static field guide and GitHub Pages

`site/` contains a responsive, dependency-free public field guide. It offers selectable single/paired flavor charts, elevation-by-varietal visualization, a base/secondary process glossary, and price breakdowns by origin, varietal, process, secondary process, roast level, or roaster. It also includes a searchable and filterable coffee catalog, roaster comparisons, full origin and package details, and normalized price history. Each coffee detail has a shareable URL. The included snapshot is **clearly labeled fictional demo data**, so the site can be previewed without a database.

Publish a fresh snapshot from PostgreSQL after scraping or reviewing data:

```bash
export DATABASE_URL='postgresql+psycopg://coffee:coffee@localhost:5432/coffee_tracker'
coffee-tracker export-site
```

This replaces `site/data/catalog.json` with current releases, packages, roaster locations, and all price observations. Only public catalog data is exported; database credentials and extraction/review records are not. To update the published site, commit the changed snapshot with the rest of `site/`.

Preview locally without a build step:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory site
# Open http://127.0.0.1:8765 (use another port if this one is occupied)
```

The workflow in `.github/workflows/pages.yml` deploys `site/` when it changes on `main`. In the GitHub repository, open **Settings → Pages** and set **Build and deployment → Source** to **GitHub Actions**. Project-site URLs such as `/coffee-tracker/` are supported; no URL rewriting or server-side code is needed. A scheduled scrape can likewise run `coffee-tracker export-site` and commit the resulting snapshot whenever automated publishing is desired.

## Manual spreadsheet review

`review list` and `review export` include only the latest `needs_review` extraction for each current listing. Valid coffees, approved coffees, failed extractions, and superseded scrape records are excluded.

Export a queue and open it in Excel, LibreOffice Calc, Numbers, or another CSV editor:

```bash
coffee-tracker review export --output review-queue.csv
```

Each row contains the roaster, coffee, clickable product URL, issue summary, current metadata, and package details. For each coffee:

1. Open `product_url` and research the fields identified in `issues`.
2. Edit the metadata cells. Leave a field blank if it should remain unknown; blank editable fields clear existing values when the row is approved.
3. Set `review_decision` to `approve` when finished. Use `remove` for an ineligible listing that should be deleted and excluded from future scrapes. Leave it blank to keep the row pending; corrections in pending rows are not imported.
4. Save the file as CSV and run:

```bash
coffee-tracker review import review-queue.csv
```

Use ` | ` between multiple varieties and between package values. Package values are positional: the first mass and price correspond to the first name in `package_names`, and so on. Do not reorder package values. Masses are integer grams and prices are decimal amounts without currency symbols. `process_text` accepts written text such as `Natural with thermal shock`; known base and additional processes are normalized on import. `roast_level` accepts the existing canonical roast names.

Imports are atomic: any invalid, duplicate, or stale row prevents all changes and reports the spreadsheet line number. Re-export after a new scrape rather than importing a stale queue. Importing the same approved or removed file again is safe. Removals persist an exact-URL exclusion and delete the listing and its dependent prices; the release is also deleted when it has no remaining listings. Package masses, prices, and other metadata edited during review are retained when later extracts omit those values.

`review approve ID` remains available to approve a flagged extraction without a metadata correction.

## LLM-assisted adapter development and scheduling

`docs/llm_adapter_prompt.md` contains the authoring contract and safeguards for generating a new adapter from saved shop pages. Generated parsers must pass offline fixture tests before scheduled use; the normal scraper never depends on an LLM.

`deploy/coffee-tracker.cron.example` shows a weekly schedule. Run a small `--limit` scrape and inspect review records before enabling a full scheduled import.

## Project layout

- `coffee_tracker/models.py`: SQLAlchemy persistence model.
- `coffee_tracker/schemas.py`: strict raw extraction contract.
- `coffee_tracker/pipeline.py`: normalization, upserts, flavors, and price observations.
- `coffee_tracker/scrape.py`: run orchestration and raw HTML archives.
- `scrapers/base.py`: HTTP client, adapter contract, and JSON-LD helpers.
- `scrapers/roasters/`: one module per roaster.
- `alembic/`: database migrations and lookup seeds.
- `queries/`: current-price and analytics SQL.
- `site/`: static public field guide and its published JSON snapshot.
- `coffee_tracker/site_export.py`: public catalog and price-history exporter.
- `tests/fixtures/`: saved HTML used for offline parser tests.

Raw HTML is archived under `data/raw_pages/` and excluded from git. Product URLs are canonicalized by removing fragments and common tracking parameters.

## Data behavior

- A roaster release is separate from its product listing and bag-size variants.
- Only packages at the smallest stated retail mass are retained per listing, including all grinds at that mass. Larger commercial bags and their price observations are pruned during migration and subsequent imports.
- A price observation is inserted only when price, compare-at price, or availability changes.
- Missing or conflicting origin, variety, process, or complete pricing marks an extraction as `needs_review`; the individually sold single-origin listing is retained for manual correction rather than discarded or completed with invented data.
- A failed product scrape does not mark an existing listing unavailable.
- Only explicit, individually sold single-origin coffees are imported; blends, teas, mystery/random choices, subscriptions, composite collections, samplers, and gift boxes are excluded.
- Explicit but unrecognized varieties and flavor notes are retained as new normalized values. Clear variety aliases are consolidated without merging distinct cultivars such as Bourbon and Pink Bourbon.
- Unrecognized process text remains in `raw_process_text` for review rather than being guessed.

## Tests and linting

```bash
pytest
ruff check .
```

Unit tests use SQLite and require no running PostgreSQL service. The production current-price view uses PostgreSQL `DISTINCT ON`.
