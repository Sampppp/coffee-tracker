# Beanetics Coffee Roasters

- Location: Annandale, VA
- Collection: https://beaneticscoffee.com/collections/roasted-beans
- Platform: Shopify
- Adapter: `scrapers/roasters/beanetics.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/beanetics/`

## Suitability

The roaster is suitable for tracking. The collection has 23 products; six named blends are excluded, leaving 17 single-origin coffees. Shopify's catalog provides exact price, compare-at price, availability, size, and grind for every variant. Navigation-only products such as Roaster's Tour cannot enter discovery because links must belong to the roasted-beans collection.

## Extraction policy

The import contains 599 variants: 9 oz / 255 g, 1 lb / 454 g, 2 lb / 907 g, 5 lb / 2268 g, 8 oz / 227 g, and 12 oz / 340 g packages across up to ten grinds. Mass comes only from variant labels. Jamaican Blue Mountain's ten 8 oz variants are sold out; the other 589 variants are available.

Detailed descriptions supply variety and altitude for eight coffees. Sparse descriptions leave these fields null. Brazilian's Natural or pulped natural and Sulawesi's sun-dry method are preserved with unresolved base-process review issues. Decaf Ethiopian retains natural processing and decaffeination; Decaf Mayan retains washed processing and Mountain Water decaffeination; Decaf Sumatra's base process is unknown.

Brazilian has Medium in its title/description but a Light Roast tag. Sumatra has Medium-dark in its description but a Dark Roast tag. Both roast levels are null with conflict issues rather than arbitrarily choosing one source.

## Live verification

Run 24 imported 17 listings and 599 variants with zero skips and zero failures. Six listings are fully valid for analytics-required fields; eleven have review issues for missing metadata or the ambiguities above.
