# Via Volcan Coffee

- Shop: https://www.viavolcan.com/s/shop
- Platform: Square Online
- Adapter: `scrapers/roasters/via_volcan.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/via_volcan/`

## Suitability

The roaster is suitable for tracking. Three roasted, individually sold single-origin products are eligible. Green Unroasted Caturra is excluded following manual review. The adapter uses the site's five-second crawl delay and handles legacy numeric product URLs.

## Extraction policy

Caturra and Geisha include five grind variants each at their smallest retail mass: 12 oz / 340 g and 8 oz / 227 g. Geisha Natural has one 8 oz / 227 g regular variant. All 11 packages are available.

The green Caturra description explicitly documented the shared farm's 1,500 m average altitude. That altitude is applied to all three roasted releases, and their origin is normalized to Panama. Its Caturra-specific washed process is not copied to the Geisha products. Caturra and Geisha have no stated process; Geisha Natural explicitly states natural processing and honey/jasmine notes.

## Current state

Three releases, three listings, and 11 smallest-size packages. The excluded green product URL is persisted so future scrapes do not re-import it.
