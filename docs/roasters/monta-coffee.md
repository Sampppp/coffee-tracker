# Monta Coffee Co.

- Location: Leesburg, VA
- Shop: https://montacoffeeco.com/pages/coffee
- Platform: Shopify
- Adapter: `scrapers/roasters/monta_coffee.py`
- Adapter version: 3
- Fixtures: `tests/fixtures/monta_coffee/`

## Extraction policy

Discovery checks the Monta Collective and Baseline coffee carousels individually. The tea carousel and mystery/subscription/gift URLs are excluded. Multi-origin products are rejected during parsing, while regional single-origin Baseline coffees remain eligible.

Product identity, variant IDs, prices, and availability come from Shopify Product JSON-LD. Origin, altitude, variety, process, and flavor notes come from the labeled text description. Producer and farm come from the product metadata card when written there. Package mass comes from the variant/description mass, never Shopify's shipping-weight value.

Unknown or conflicting fields are retained as null and flagged for human review. An explicit narrative statement may clarify a generic labeled process: Finca Aurum's `Experimental` label is supplemented by its written `Sidra Natural Experimental` description. Possible values are never inferred from images or general coffee knowledge.

## Current live verification

The policy-expansion run discovered 22 candidates, imported 20, skipped the Multimode and Obscura multi-origin blends, and failed 0. Mystery Coffee was excluded during discovery. Yessica Parra, Iris Cream, and Oscar Hernandez Tabi are included with review flags; Colombia Regional Huila and Finca Aurum imported with conclusive metadata.
