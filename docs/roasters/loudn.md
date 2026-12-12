# Loud'n Roasted Coffee Roasters

- Location: Chantilly, VA
- Collection: https://loudnroasted.com/single-origin/
- Platform: WooCommerce
- Adapter: `scrapers/roasters/loudn.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/loudn/`

## Suitability

The roaster is suitable for tracking. Nine individual single-origin products have explicit one-time prices and custom options. These are simple WooCommerce products rather than normal variation records, so the adapter parses the custom-option inputs and their price rules. Subscription discounts are excluded.

## Extraction policy

Brazil, Colombia, Decaf Colombia, Ethiopia, Guatemala, and Tanzania have 1 lb / 454 g and 5 lb / 2268 g options across Whole Bean and six grinds, for 14 packages each. Indonesia, Mexico, and Peru have seven 1 lb packages each. Total: 105 packages, all available.

The 5 lb option adds $79 to the $21 base price. A browser check confirmed the rendered final total is $100, which is what the adapter records. Products with 1LB only in their title do not get invented 5 lb variants.

Peru has Medium in its title but Light-Medium in its roaster notes, so roast level is null with a conflict issue. Indonesia preserves Extra Dark with a canonical-roast review issue. Decaf Colombia retains EA sugar cane decaffeination with unknown base process; the word natural in the decaffeination phrase is not treated as the coffee's base process. No products state variety, so all nine require review.

## Live verification

Runs 29 and 30 each imported nine listings and 105 packages with zero skips and zero failures. An interim Natural assignment for Decaf Colombia was corrected and removed. Final availability and one-time prices are clean.
