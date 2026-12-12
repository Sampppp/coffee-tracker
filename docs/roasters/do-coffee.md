# Do Coffee Roasters

- Shop: https://www.onedocoffee.com/s/shop
- Platform: Square Online
- Adapter: `scrapers/roasters/do_coffee.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/do_coffee/`

## Suitability

The roaster is suitable for tracking. Square's current public catalog contains six products, of which Guji Ethiopia and La Primavera Colombia are eligible individually sold single-origin coffees. The adapter uses the site's five-second crawl delay.

The sitemap contains retired coffee products, so discovery uses the current catalog feed rather than old sitemap entries. The One Blend, Do Blend, glass, and tote are excluded.

## Extraction policy

Each coffee includes its 12 oz / 340 g and 5 lb / 2268 g variants. Exact current prices and availability come from SKU records. La Primavera has a sale badge but identical current and regular prices, so compare-at price remains null.

Guji is washed with peach, cocoa, lemon candy, and black tea notes. La Primavera is natural with white peach, hazelnut, vanilla, and orange peel notes. Neither product states a variety, so both are flagged for review without inferring one.

## Live verification

Run 21 imported two listings and four packages with zero skips and zero failures. All packages were available. Both listings have only the expected missing-variety review issue.
