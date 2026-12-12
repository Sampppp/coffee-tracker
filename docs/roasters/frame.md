# Frame Coffee Roasters

- Location: Vienna, VA
- Shop: https://www.framecoffeeroasters.com/shop
- Platform: Squarespace
- Adapter: `scrapers/roasters/frame.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/frame/`

## Suitability

The roaster is suitable for tracking. The current shop contains four eligible single-origin coffees with exact prices and availability. Product pages provide 250 g retail mass, origin, process, roast level, tasting notes, and narrative metadata. Two espresso blend products and a tote are excluded.

## Extraction policy

Each coffee has one 250 g package. Colombia Huila Supremo remains imported as sold out with its $23 price. Ethiopia is natural at 1,900–2,300 m with the Worka Chelchele community and washing station. Honduras is washed with Silvestre Vasquez, Joel Lopez, Los Lesquines, and Bourbon/Caturra/Catuai. Decaf Colombia's `washed_decaffeination` label is retained as washed plus decaffeination and its altitude is 1,700–2,100 m.

Ethiopia, Colombia Huila, and Decaf Colombia have unknown variety and are flagged for review. No values are extracted from packaging images.

## Live verification

Run 23 imported four listings and four packages with zero skips and zero failures. Three packages were available and Colombia Huila was sold out. Honduras is valid for all analytics-required fields; the other three have only missing-variety issues.
