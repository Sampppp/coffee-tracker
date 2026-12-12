# Lost Socks Coffee Roasters

- Location: Washington, DC
- Collection: https://lostsockroasters.com/collections/coffee
- Platform: Shopify
- Adapter: `scrapers/roasters/lost_socks.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/lost_socks/`

## Suitability

The roaster is suitable for tracking. The collection has five eligible single-origin coffees and two blends. The blends are excluded. Exact variant prices, availability, sizes, and grinds come from Shopify's current catalog.

## Extraction policy

Each coffee has 10 oz / 283 g and 5 lb / 2268 g variants across Whole Bean, Espresso, Pour Over, Drip, and French Press, for 50 total packages. All are available.

Written fields supply country, region, producer, farm, altitude, variety, process, and tasting notes. Yabitu Koba washed and natural remain separate releases. The natural listing's `Na tural` typo normalizes to Natural while the original description remains archived. Colombia Decaf retains washed processing and sugarcane decaffeination.

## Live verification

Run 35 imported five listings and 50 packages with zero skips and zero failures. All five listings are valid for analytics-required fields and generated no review issues.
