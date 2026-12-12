# Roasting Plant Coffee

- Shop: https://roastingplant.com/collections/shop
- Platform: Shopify
- Adapter: `scrapers/roasters/roasting_plant.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/roasting_plant/`

## Suitability

The roaster is suitable for tracking. Product identity, origin text, variant pricing, availability, bag sizes, and grind options are clear enough to import. Missing variety and some conflicting process fields require human review but do not make the roaster unusable.

## Extraction policy

Discovery intersects collection product links with Shopify catalog products explicitly tagged `Single Origin`. Explicit Blend titles/handles are excluded even if miscategorized with a Single Origin tag; Block Party Blend is one such exception. Gifts and merchandise are excluded.

The Shopify catalog supplies exact product and variant IDs, prices, availability, and size/grind options. Mass comes from variant labels such as 8oz/12oz/16oz, not the shipping-weight field. Origin and process come from the product flavor fields, while variety, producer, estate, and tasting notes come from written descriptions when available.

Missing fields are retained as null and flagged. Conflicting process statements are also flagged with both sources preserved. Ethiopia Dumerso and Jamaica Appleton each have a fully-washed process field but a natural-processing narrative, so their normalized base process is unknown pending review.

## Live verification

The final run imported 11 individually sold single-origin listings with 0 skips and 0 failures. All origin countries were populated after title fallback. Most listings require review for unknown variety; this is expected from the site's written content rather than a parser failure.
