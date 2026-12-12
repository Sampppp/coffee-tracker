# Swing's Coffee Roasters

- Location: Alexandria, VA
- Collection: https://www.swingscoffee.com/collections/all-coffee
- Platform: Shopify
- Adapter: `scrapers/roasters/swings.py`
- Adapter version: 1
- Fixtures: `tests/fixtures/swings/`

## Suitability

The roaster is suitable for tracking. The all-coffee collection has 21 products; seven are eligible single-origin offerings. Blends, including the 50/50 Half-Caf post-roast blend, are excluded. Brazil Legender and Nicaragua Jinotega are retained as single-country regional/community lots, not multi-origin blends.

## Extraction policy

Each coffee has 12 oz / 340 g and 5 lb / 2268 g variants across Whole Bean, Coarse, Drip, and Fine, for eight variants per coffee. All 56 variants were available. Newer products whose Shopify API descriptions are blank are parsed from their HTML narrative and labeled fields.

Ethiopia Bombe, Flores Komodo Dragon, Nicaragua Jinotega, and Brazil Legender have explicit base processes. Papua New Guinea Okapa has unknown process. Both sugar-cane decafs retain decaffeination text with unknown base process. No product states variety, so all seven are flagged.

Decaf Espresso names Jerico/Huila in its own description but also includes a Decaf Colombia block naming Risaralda. Its region and altitude remain null with a conflict review issue. Decaf Colombia itself retains Risaralda and 1,400–1,800 m.

## Live verification

Run 26 imported seven listings and 56 variants with zero skips and zero failures. All listings require missing-variety review, with the additional decaf/process and regional issues above.
