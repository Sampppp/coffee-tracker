# Caffe Amouri

- Location: Vienna, VA
- Shop: https://caffeamourionline.square.site/beans
- Platform: Square Online
- Adapter: `scrapers/roasters/caffe_amouri.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/caffe_amouri/`

## Suitability

The roaster is suitable for tracking. Square's current two-page catalog has 207 items; 15 are clearly identifiable single-origin bean products. Blends, café items, teas, equipment, and Sunset Select Decaf without an identifiable origin are excluded. The adapter uses the site's five-second crawl delay.

## Extraction policy

Most coffees have 8 oz / 227 g and 16 oz / 454 g packages. Jamaica Blue Mountain also has a 4 oz / 113 g option. Total: 31 packages, all available. Exact prices come from SKU records.

Written fields provide origin, region, variety, process, roast, altitude, and tasting notes. Decaf Brazil retains natural processing and water decaffeination; Decaf Mexico retains washed processing and water decaffeination. Monsooned Malabar preserves its monsoon-curing description with an unresolved base-process issue. Variety is unknown for Monsooned Malabar, Decaf Brazil, and Adventure Ethiopia.

## Live verification

Run 37 imported 15 listings and 31 packages with zero skips and zero failures. Twelve listings are valid for analytics-required fields; the three listings above require review.
