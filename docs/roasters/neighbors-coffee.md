# Neighbors Coffee Roasters

- Location: Rockville, MD
- Shop: https://neighborscoffee.shop/collections/all
- Platform: Shopify
- Adapter: `scrapers/roasters/neighbors_coffee.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/neighbors_coffee/`

## Suitability

The roaster is suitable for tracking. Product pages expose structured metafields for origin, producers, process, varieties, and tasting notes, even when the ordinary Shopify description is empty. Variant IDs, prices, availability, and package sizes are reliable.

## Extraction policy

Discovery includes Coffee Beans products explicitly titled Single Origin and excludes explicit blends and boxed coffee. Metafields take precedence over prose inference. Missing fields remain null for review. Bombe Mosto has an anaerobic process but no conclusive washed/natural/honey base process and is flagged.

Variety splitting preserves combined names such as Red & Yellow Castillo and Red and Yellow Caturra. Cultivar codes grouped in parentheses are separated: Shantewene becomes Heirloom, 74112, and 74165. Package masses come from retail labels rather than shipping weights.

## Live verification

The final run imported 12 listings with 0 skips and 0 failures. Natural Dragon Fruit and Natural Passion Fruit are natural co-fermented Gesha/Castillo lots; Honey Blackberry is a honey co-fermented Castillo lot. All origin countries were populated from the metafields.
