# Adulis Coffee & Roastery

- Location: Silver Spring, MD
- Shop: https://adulisstore.com/collections/all
- Platform: Shopify
- Adapter: `scrapers/roasters/adulis.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/adulis/`

## Suitability

The roaster is suitable for tracking. Seventeen current products are eligible single-origin Ethiopian coffees. House Coffee explicitly identifies Yirgacheffe and Espresso Roast identifies Sidamo, both stating `single origin, not a blend`. The digital gift card, multi-coffee sets, and separate 5 lb commercial listings are excluded.

## Extraction policy

Each eligible product has one available whole-bean 1 lb / 454 g package. The Limmu and Harrar 5 lb pages were removed during manual review because equivalent 1 lb listings are tracked. Discovery now rejects products whose smallest stated package exceeds 1,000 g.

Origin, region, washed process, roast, elevation, and tasting notes come from written fields. Manual review added Heirloom as the variety for the catalog.

## Current state

Seventeen releases, 17 listings, and 17 smallest-size packages. Both commercial product URLs are persisted as exclusions so future scrapes do not re-import them.
