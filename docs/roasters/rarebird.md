# Rare Bird Coffee Roasters

- Location: Falls Church, VA
- Collection: https://www.rarebirdcoffee.com/coffee
- Platform: Wix
- Adapter: `scrapers/roasters/rarebird.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/rarebird/`

## Suitability

The roaster is suitable for tracking. The Coffee page has four fixed single-origin products. Wix product data supplies exact variant IDs, prices, inventory, size selections, and grind selections. Two blends and instant coffee are excluded.

## Extraction policy

Each coffee has 12 oz / 340 g and 5 lb / 2268 g variants across eight grinds, for 16 variants per coffee and 64 total. A 4.5 oz selection exists in three products' option definitions but has no product-item records, so no price or availability is inferred for it.

Colombia La Muralla is washed from San Agustin, Huila with Caturra, Castillo, Colombia, and Pink Bourbon. India Ratnagiri is anaerobic natural from Karnataka with Chandragiri. Ethiopia Tima is washed but has a blank variety field. Decaf Amatenango is from Mexico and retains Mountain Water Decaf with unresolved base process and unknown variety.

## Live verification

Run 25 imported four listings and 64 variants with zero skips and zero failures. All variants were available. Colombia and India are valid for analytics-required fields; Ethiopia and Decaf require review.
