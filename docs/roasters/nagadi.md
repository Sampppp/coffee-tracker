# Nagadi Coffee

- Location: Silver Spring, MD
- Shop: https://www.nagadicoffee.com/
- Platform: Square Online
- Adapter: `scrapers/roasters/nagadi.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/nagadi/`

## Suitability

The roaster is suitable for price tracking. Its sitemap identifies nine individually sold 8 oz coffee bags, and Square's public catalog CDN provides exact current prices and availability. The adapter uses a five-second request delay to match robots.txt.

The catalog has no written product descriptions. Country codes in titles provide origins for eight listings. Explicit title text also supplies Chiroso variety, Chelchele and Takengon place names, and the Finca Loma Verde, Gera Estate, and Butare Farm names. No other origin details are inferred from outside knowledge.

## Extraction policy

Each listing is imported as one 8 oz / 227 g package. Sold-out listings remain in the catalog with their listed prices and unavailable status. Prepared drinks, teas, equipment, gift cards, and other non-bag products are excluded by discovery.

Every listing needs review for missing process. All except Colombia Finca Loma Verde need review for missing variety. Caravela also needs review for unknown country and single-origin eligibility because its title alone does not establish an origin. These omissions remain null rather than being inferred from packaging images or external sources.

## Live verification

Run 15 imported nine listings with zero skips and zero failures. Four were available: Colombia Finca Loma Verde Chiroso, Ethiopia Ocholo Bedecho, Honduras Lennon Diaz, and Indonesia Sumatra Takengon. Burundi Busasa, Caravela, Ethiopia Chelchele, Ethiopia Gera Estate, and Rwanda Butare Farm were sold out.
