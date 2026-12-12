# Chesapeake Coffee Roasters

- Location: Crofton, MD
- Shop: https://chesapeake.coffee/collections/all-coffees
- Platform: Shopify
- Adapter: `scrapers/roasters/chesapeake.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/chesapeake/`

## Suitability

The roaster is suitable for tracking. The All Coffees collection contains 30 products; eight are tagged `Single Origin` and have sufficient written origin information. Blends, flavored coffees, and non-coffee items are excluded. Subscription purchase options are ignored in favor of one-time retail prices.

## Extraction policy

Shopify's catalog supplies exact variant prices and availability. Product-page HTML supplies region, processing, elevation, producer, roast, and tasting notes. Nighthawk Decaf is mapped to Honduras from its documented COMSA/La Paz–Marcala origin; its Swiss Water decaffeination is preserved without assigning an unstated base coffee process. Bird Friendly Guatemala has an empty processing field and remains unknown.

Each coffee has four packages: 12 oz / 340 g and 2.2 lb / 998 g, each in Whole Bean and Ground forms. Costa Rica's four variants are sold out but retain their $22.00 and $42.40 prices. The other 28 packages are available. Prices range from $19.00 to $42.40.

No products state variety, so all eight require review. Bird Friendly Guatemala additionally requires process review, and Nighthawk requires base-process review.

## Live verification

Run 39 imported eight listings and 32 packages with zero skips and zero failures. Imported origin, normalized process, price, availability, and review values matched the fixture audit.
