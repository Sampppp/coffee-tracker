from coffee_tracker.normalize import canonicalize_url, normalized_key, slugify, variant_key


def test_url_canonicalization_removes_tracking_and_shopify_variant():
    url = "HTTPS://Shop.Example/products/gesha/?utm_source=email&variant=123#details"
    assert canonicalize_url(url) == "https://shop.example/products/gesha"


def test_normalization_handles_accents_and_punctuation():
    assert normalized_key("Piendamó — Co-fermented") == "piendamo co fermented"
    assert slugify("Pink Bourbon") == "pink-bourbon"


def test_variant_key_prefers_stable_external_id():
    assert variant_key("abc", "Changed title", 250, None) == "external:abc"
