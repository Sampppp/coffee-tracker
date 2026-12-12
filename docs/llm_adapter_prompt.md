# LLM scraper-adapter authoring prompt

Use this prompt with saved collection/product HTML and JSON-LD samples. The LLM helps author an adapter; normal scheduled runs remain deterministic and do not call an LLM.

## Inputs to provide

- Roaster name and shop URL.
- Two or three representative single-origin product pages, saved as HTML.
- A collection or sitemap sample used for product discovery.
- `coffee_tracker/schemas.py`, `scrapers/base.py`, and one existing adapter when available.
- Any known ground-truth values for the fixture pages.

## Prompt

Create a Python roaster adapter for Coffee Tracker. Return the adapter module and pytest tests using the supplied HTML fixtures.

Requirements:

1. Subclass `scrapers.base.RoasterScraper` and decorate it with `@register_scraper("<slug>")`.
2. Implement `discover_product_urls()` and `parse_product(page)`.
3. Prefer JSON-LD and platform product JSON over fragile CSS selectors. Use BeautifulSoup for the remaining fields.
4. Return `RawCoffeeProduct`; never write to the database and never fetch pages inside `parse_product`.
5. Product discovery should exclude blends, subscriptions, mystery/random/roaster's-choice products, composite collections, samplers, gift boxes, merchandise, brewing equipment, and duplicate tracking/variant URLs. Keep explicitly defined decaf single-origin coffees sold individually.
6. Extract every package option separately. Convert masses to integer grams and preserve ISO currency codes. Never derive price per dose; the database view does this.
7. Preserve source terminology in `process_text`, variety strings, and flavor strings. Do not perform database normalization in the adapter.
8. Extract altitude ranges into minimum and maximum MASL values.
9. Use `None` or an empty list when a value is absent. Never infer country, cultivar, processing, altitude, or tasting notes from the product name or general coffee knowledge.
10. Do not mistake recipe/rest guidance for flavor notes. Put extraction guidance in `general_notes`.
11. Use stable external product/variant IDs when the shop exposes them.
12. Add fixture tests for every supplied product, including multiple bag sizes, sold-out products, and incomplete metadata when present.
13. Keep selectors and platform assumptions explicit so future failures are easy to diagnose.

After generation, run `coffee-tracker test-scraper`, inspect the JSON against the pages, and review imported records with `coffee-tracker review list` before approving the adapter for scheduled use.
