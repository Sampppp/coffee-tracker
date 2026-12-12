from datetime import UTC, datetime

from scrapers.base import ProductPage, extract_json_ld, product_json_ld


def test_json_ld_extraction_flattens_graph_and_ignores_bad_json():
    html = """
    <script type="application/ld+json">not json</script>
    <script type="application/ld+json">
      {"@context":"https://schema.org","@graph":[
        {"@type":"WebPage","name":"Shop"},
        {"@type":"Product","name":"Gesha","offers":{"price":"28.00"}}
      ]}
    </script>
    """
    documents = extract_json_ld(html)
    assert len(documents) == 3
    page = ProductPage(
        url="https://shop.example/gesha",
        html=html,
        structured_data=documents,
        fetched_at=datetime.now(UTC),
    )
    assert product_json_ld(page)["name"] == "Gesha"
