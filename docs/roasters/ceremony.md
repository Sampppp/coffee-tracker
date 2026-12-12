# Ceremony Coffee Roasters

- Location: Annapolis, MD
- Collection: https://ceremonycoffee.com/collections/single-origin
- Platform: Shopify
- Adapter: `scrapers/roasters/ceremony.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/ceremony/`

## Suitability

The roaster is suitable for tracking. The single-origin collection and Shopify catalog provide six fixed coffees with exact variant prices, availability, and retail package labels. Product pages provide origin, region, cultivar, process, roast, elevation, harvest, tasting notes, and narrative provenance.

Relationship Driven is excluded because the green coffee buyer selects a rotating lot. `12oz - 6/case` variants are excluded as multi-unit packs. Grind choices are not separate priced variants and do not create duplicate packages.

## Extraction policy

Each coffee includes its individually sold 12 oz / 340 g, 2 lb / 907 g, and 5 lb / 2268 g packages. Package mass comes only from variant labels, not Shopify shipping weights. Narrative elevation ranges supplement the summary elevation where explicitly stated. A leading JARC designation is applied to the following numeric cultivars in the shared cultivar field.

Colombia José Martínez retains the raw process `prolonged anaerobic fermentation` and is flagged for review because no washed, natural, honey, or other conclusive base process is stated. No base process is inferred from the fermentation narrative.

## Live verification

Runs 16 and 17 each imported six listings and 18 retail packages with zero skips and zero failures. All variants were available. The six coffees are Uganda Sironko Honey, Colombia José Martínez Pink Bourbon, Colombia Transformation Chiroso, Ethiopia Keramo, Mexico Las Tejedoras, and Ethiopia Othosololo. Only José Martínez requires analytics-field review.
