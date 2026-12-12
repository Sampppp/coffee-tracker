# Grace Street Coffee

- Location: Washington, DC
- Shop: https://www.gracestcoffee.com/shop/coffee
- Platform: Squarespace
- Adapter: `scrapers/roasters/grace_street_coffee.py`
- Fixtures: `tests/fixtures/grace_street_coffee/`

## Extraction policy

Discovery excludes blends, gifts, subscriptions, roaster's-choice products, mystery/random products, samplers, bundles, collections, and teas. Squarespace's `.product-detail[data-context]` JSON supplies exact product IDs, variant IDs, prices, availability, size attributes, and written descriptions.

Only explicit, individually sold single-origin lots are imported. Composite/development lots are skipped. Unknown variety, base process, country, tasting notes, or package mass are retained as null and flagged for human review. Possible varieties listed in general farm narratives are not treated as the lot's actual variety.

Package ounces/pounds are converted to grams: 12 oz → 340 g and 5 lb → 2,268 g. Sumatra is geographically normalized to Indonesia while `Aceh, Sumatra` remains the region.

## Current live verification

The policy-expansion run checked 10 candidates, imported 9, skipped only the Young Coffee Alliance composite lot, and failed 0. Cinnamon and Peach have unknown package mass; Cinnamon and Ayla have unknown variety; Ethiopia Decaf has unknown variety and process. All four remain available for manual review.

The holiday gift box, Rose Park Blend, 3210 Blend, and both roaster's-choice subscriptions were excluded during discovery.
