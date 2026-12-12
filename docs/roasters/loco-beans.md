# LoCo Beans Coffee

- Location: Leesburg, VA
- Shop: https://locobeanscoffee.com/shop
- Platform: Squarespace
- Adapter: `scrapers/roasters/loco_beans.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/loco_beans/`

## Suitability

The roaster is suitable for tracking. Fourteen current listings were reviewed and eight eligible single-origin coffees imported. Explicit blends, Vietnamese Dalat (whose description says `Blend`), and Espresso Grande and Masters' Roast without established single-origin eligibility are excluded.

## Extraction policy

Current shop links provide discovery. Embedded Squarespace product data supplies exact per-variant price, stock state, external IDs, and grind. Each coffee has seven grind options: Whole Bean, French Press, Electric Percolator, Medium (Keurig), Drip (Permanent Filter), Drip (Paper Filter), and Espresso. All 56 packages are available. Retail mass is 11 oz / 312 g from each title; shipping weight is ignored. The adapter uses a five-second request delay to avoid storefront rate limiting.

Origins, regions, Daterra, Thangathi, Pacamara, natural processing, decaffeination, and tasting notes come from written product data and descriptions. Kona and Bolivia Pacamara are natural processed. Sidamo preserves Swiss Water decaffeination with an unresolved base coffee process. Most other processes and varieties remain unknown. Bolivia Pacamara is the only listing complete for analytics-required fields.

Prices: Brazil $12.75, Kenya $13.75, Ethiopia Yirgacheffe and Sumatra $14.00, Colombia $14.50, Sidamo Decaf $14.75, Bolivia Pacamara $15.00, and Kona $39.00.

## Live verification

Run 40 imported eight listings and 56 packages with zero skips and zero failures. One listing is valid and seven require review; all packages are available.
