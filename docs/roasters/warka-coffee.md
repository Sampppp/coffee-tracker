# Warka Coffee

- Location: Rockville, MD
- Shop: https://www.warkacoffee.com/shop#coffee-grid
- Platform: Custom Next.js storefront
- Adapter: `scrapers/roasters/warka_coffee.py`
- Adapter version: 2
- Fixtures: `tests/fixtures/warka_coffee/`

## Suitability

The roaster is suitable for tracking. Four eligible roasted single-origin product pages provide explicit region, zone, process, varietal, tasting notes, roast options, package sizes, and prices. House Blend, Espresso, the tasting set, and unroasted green coffee are excluded.

## Configurable products

Process selections represent distinct releases. The adapter's `parse_products()` expansion creates separate records for Yirgacheffe (Washed/Natural), Sidama (Washed/Natural), and Guji (Natural/Washed), plus Limu Jimma (Washed). Process query parameters distinguish listings sharing the same source page.

JSON-LD offers are ordered by process and then size; the parser refuses to guess if the offer count does not match that mapping. Prices therefore remain process-specific. Package masses are converted from retail size labels. Roast and grind options are retained in notes; the summary roast badge supplies the normalized default roast level.

## Live verification

The final run checked four product URLs, imported seven releases and 25 package options, and failed 0. No metadata review flags were required.
