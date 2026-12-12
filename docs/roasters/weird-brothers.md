# Weird Brothers Coffee

- Location: Herndon, VA
- Collection: https://weirdbrothers.com/collections/single-origin-coffee
- Platform: Shopify
- Adapter: `scrapers/roasters/weird_brothers.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/weird_brothers/`

## Suitability

The roaster is suitable for tracking. The collection contains five individual single-origin coffees and a sampler box. The sampler is excluded as a composite product. Exact variant prices and availability come from Shopify's catalog.

## Extraction policy

Peru Gesha has six 12 oz / 340 g variants. Costa Rica, Ethiopia, Bolivia, and Tanzania each have 12 oz / 340 g, 2 lb / 907 g, and 5 lb / 2268 g variants across six grinds. The total is 78 variants, all available.

Peru includes Gilmer Mejia, Finca Ecológica Agua Colorada, Gesha, washed process, and Joen/Cajamarca. The other four do not state botanical variety. Tanzania's Peaberry is bean morphology and is not treated as a variety.

Ethiopia's narrative says depulped before drying while its process label says Natural. The raw Natural label is retained with a conflict issue. Tanzania's region is preserved as `Southern Blend` with a review issue rather than replaced with an inferred region.

## Live verification

Run 28 imported five listings and 78 variants with zero skips and zero failures. Peru is valid for analytics-required fields. The other four require missing-variety review, plus the documented Ethiopia and Tanzania issues.
