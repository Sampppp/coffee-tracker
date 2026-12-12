# Thread Coffee Roasters

- Location: Baltimore, MD
- Store: https://threadcoffee.com/store/#Coffee
- Platform: WooCommerce
- Adapter: `scrapers/roasters/thread.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/thread/`

## Suitability

The roaster is suitable for tracking. The public WooCommerce Store API supplies current products, categories, descriptions, and tags. Product-page variation data supplies exact price and availability for every size/grind combination. The site's identified scraper requests work without browser automation.

## Extraction policy

The Coffee category contains 15 products. Five blends are excluded, leaving ten individually sold single-origin coffees. Subscriptions, gift cards, merchandise, and brewing supplies are outside that category and excluded.

Every coffee includes 12 oz / 340 g and 5 lb / 2268 g packages across eight grind options, for 16 variants per coffee and 160 total. Mass comes from retail size slugs, never WooCommerce shipping weights. Grind labels and exact variant prices are preserved. ANEI's 5 lb Extra Fine Turkish variant is $124 rather than $130; the API reports no separate compare-at price, so no sale is inferred.

Process is extracted only from explicit narrative or tags. Banko, Pangoa, and Fero are washed; Telamo is natural. Decaf COMSA retains Mountain Water Process with an unresolved base-process review issue. Hingakawa, ANEI, Las Diosas, Comsa, and Kodukak have no stated process. Kodukak alone states Bourbon variety. All other varieties remain null for review.

## Live verification

Run 20 imported ten listings and 160 variants with zero skips and zero failures. All variants were in stock. Every listing has at least one review issue due to missing variety and/or process, available through the normal review workflow.
