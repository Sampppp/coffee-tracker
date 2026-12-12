# Foundation Coffee Roasters

- Location: Fairfax, VA
- Shop: https://www.foundation-coffee.com/shop
- Platform: Square Online
- Adapter: `scrapers/roasters/foundation.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/foundation/`

## Suitability

The roaster is suitable for price and availability tracking despite sparse text. The current Square catalog contains 85 items, including 13 retail bag listings. Seven bags explicitly identify one country in their titles and are included. Named house/winter blends are excluded. African Flower, Decaf, Foundation, and Blackbird are also excluded because their parsable text does not establish single-origin eligibility. No information is inferred from packaging images.

## Extraction policy

Country, Sidamo region, natural-process abbreviation, anaerobic-process wording, and retail mass come only from listing titles. Prices and availability come from current SKU records. Each coffee has one available package: three 12 oz / 340 g bags and four 8 oz / 227 g bags. Prices range from $19.50 to $24.50.

Every listing requires review for unknown variety. Brazil, Burundi, Kenya, and Rwanda also lack written process information. The Ethiopia and Colombia listings explicitly say anaerobic but do not state a standard base process, so their base process remains unresolved. Sidamo is the only fully stated process, via `(n)` in its title. Other image-only metadata remains null.

## Live verification

Run 38 imported seven listings and seven packages with zero skips and zero failures. All packages were available, and all seven listings were marked `needs_review` as expected.
