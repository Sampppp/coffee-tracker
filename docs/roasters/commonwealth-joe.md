# Commonwealth Joe Coffee Roasters

- Location: Arlington, VA
- Shop: https://commonwealthjoe.com/pages/shop-coffee-beans
- Platform: Shopify
- Adapter: `scrapers/roasters/commonwealth_joe.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/commonwealth_joe/`

## Suitability

The roaster is suitable for tracking. Shopify's current catalog and product pages provide eight fixed single-origin coffees with exact prices, availability, and detailed source metadata. The landing page's generic Sold out labels are stale; current product variants and product pages confirm availability.

Blends, Roaster's Choice products, boxed cold brew, subscriptions, gift cards, oat milk, and merchandise are excluded.

## Extraction policy

Each coffee has 12 oz / 340 g, 2 lb / 907 g, and 5 lb / 2268 g variants across six grind options, for 18 variants per coffee and 144 total. All are available.

Origin, varieties, processes, roast levels, elevations, tasting notes, and named cooperatives are extracted from written descriptions. Gunston Willows retains its multi-region Colombia text and raw `Bourbom` spelling rather than silently correcting the source. Humpback Hike retains Decaf with unresolved base process and decaffeination method.

Blue Ridge Bluff names Kerinci/Gunung Tujuh in its headline but Lake Toba in its origin field. Region and altitude remain null with a conflict issue; wet-hulled process and varieties are retained.

## Live verification

Run 27 imported eight listings and 144 variants with zero skips and zero failures. Six listings are valid for all analytics-required fields; Humpback Hike and Blue Ridge Bluff require review.
