# Vent Coffee Roasters

- Location: Baltimore, MD
- Shop: https://ventcoffee.square.site/
- Platform: Square Online
- Adapter: `scrapers/roasters/vent.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/vent/`

## Suitability

The roaster is suitable for tracking. Square's current public product feed distinguishes active catalog entries from the many retired products in the sitemap. Product descriptions and SKU records provide prices, availability, retail bag sizes, and source metadata. The adapter uses the site's required five-second crawl delay and handles both alphanumeric and legacy numeric product URLs.

## Extraction policy

The current feed yields 11 eligible whole-bean coffees. Individually sold 12 oz / 340 g, 2 lb / 907 g, 5 lb / 2268 g, and 4 oz / 113 g bags are imported. Combo SKUs are excluded. Blends, instant coffee, cascara, prepared drinks, food, events, equipment, and merchandise are excluded. Sold-out products and variants retain their listed prices and unavailable status.

Empty labeled fields remain null. Natural processing and UVWV decaffeination are both retained for Decaf Ethiopia. EA Sugarcane is preserved for Decaf Colombia but flagged because it does not establish a base process.

Whiskey Aged Coffee has a title saying Ethiopia but a description explicitly saying Venezuela. Its origin and region are null with a conflict review issue. The separate Barrel Aged Coffee release explicitly identifies El Salvador, Monte Verde, Santa Ana.

## Live verification

Runs 18 and 19 each imported 11 listings with zero skips and zero failures. The final run contains 28 packages. An intermediate empty-label parsing issue was corrected, its two erroneous variety associations and one erroneous producer value were removed, and the final audit confirmed clean fields. Missing varieties and the two process/origin issues above remain available through the review workflow.
