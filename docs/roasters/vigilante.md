# Vigilante Coffee Company

- Location: Hyattsville, MD
- Collection: https://www.vigilantecoffee.com/collections/coffee-beans
- Platform: Shopify
- Adapter: `scrapers/roasters/vigilante.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/vigilante/`

## Suitability

The roaster is suitable for tracking. The collection yields 16 eligible single-origin offerings after excluding multi-origin blends and undocumented Pitango/Community products. Single-country community lots such as El Fuego, Mexico Mazateca, and Peru Darkslide remain included.

## Extraction policy

The import has 100 variants across 6 oz / 170 g, 12 oz / 340 g, and 5 lb / 2268 g retail formats. Yemen has two available and two sold-out variants; the other 98 variants are available. Exact grind options and prices are preserved.

Written fields supply origin, region, variety, process, roast, altitude, farms/stations, producers, and tasting notes. UMD Alumni Coffee states only Colombian origin, so its missing process and variety remain for review. Cafe Tio Conejo retains double anaerobic fermentation details plus the explicit washed/dried base. Las Flores retains advanced washed processing and EA decaffeination. Mexico TB Decaf retains washed processing and EA decaffeination.

## Live verification

Runs 33 and 34 each imported 16 listings and 100 variants with zero skips and zero failures. Final state has 98 available variants and two sold out. Fifteen listings are valid for analytics-required fields; UMD is the only needs-review listing.
