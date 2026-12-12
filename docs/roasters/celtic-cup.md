# Celtic Cup Coffee Roasting

- Location: Silver Spring, MD
- Shop: https://celtic-cup-coffee.square.site/s/order
- Platform: Square Online
- Adapter: `scrapers/roasters/celtic_cup.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/celtic_cup/`

## Suitability

The roaster is suitable for tracking. Square's public catalog CDN exposes current product descriptions and exact prices. The adapter uses a five-second request delay to match the site's robots.txt crawl-delay.

The regular and decaf category feeds are used instead of relying solely on the sitemap, which contains stale products. Product IDs without current catalog records are skipped. Tanzania Utengule and several retired/wholesale IDs were stale during setup and were not imported.

## Extraction policy

Each eligible product is imported as one 1 lb / 454 g package because the category explicitly defines that retail format. Roast-level SKUs are preserved as options in notes rather than duplicated as bag variants. Sample packs, teas/cascara, accessories, and wholesale products are excluded.

Descriptions supply origin, farm/producer when explicit, variety, process, altitude, and flavor notes. Missing fields remain null for review. Ethiopia Sidamo retains both natural processing and Swiss Water decaffeination. Nicaragua Yesenia has no stated base process; Costa Rica, Ethiopia, and Sumatra have unknown variety.

## Live verification

The live run imported six current products with 0 skips and 0 failures: Colombia La Primavera, Costa Rica La Amistad, Ethiopia Sidamo SWP, Kenya Mukangu Factory, Nicaragua Yesenia's Perseverance, and Sumatra Mandheling.
