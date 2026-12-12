# Harrar Coffee & Roastery

- Location: Washington, DC
- Shop: https://shop.harrarcoffeeroastery.com/
- Platform: Shopify
- Adapter: `scrapers/roasters/harrar.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/harrar/`

## Suitability

The roaster is suitable for tracking. Gift cards, samplers, green unroasted coffee, and commercial-only 5 lb pages are excluded. Seventeen roasted single-origin product URLs are eligible. Product descriptions supply origin, process, roast, elevation, variety, and tasting notes where available.

## Extraction policy

Only each listing's smallest stated retail mass is retained, including all six grind options at that mass. Ethiopia Harrar Dark and Ethiopia Yirgacheffe Medium each had separate 5 lb pages sharing releases with 12 oz pages; the commercial listings were removed while the roasted releases and small packages remain. Green Harrar, Limu, Sidama, and Yirgacheffe were also removed following manual review.

The blank 16 OZ Colombia Decaf page remains imported with unknown process and variety. Sold-out products and their last prices are retained. Special / Light roast designations remain preserved with review issues.

## Current state

Seventeen releases, 17 listings, and 97 smallest-size packages, of which 73 are available. Excluded raw and commercial URLs are persisted so future scrapes do not re-import them.
