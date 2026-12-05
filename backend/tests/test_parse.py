from pathlib import Path

import pytest

from ai_core import parse

FIX = Path(__file__).parent / "fixtures" / "stores"


def load(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_jsonld_product():
    p = parse.parse_product(load("jsonld_product.html"), "https://shop.example/p/sweater")
    assert p.name == "Merino Crewneck Sweater"
    assert p.brand == "Northfield"
    assert p.color_text == "Heather Grey"
    assert p.image_url == "https://shop.example/media/catalog/sweater-grey-front.jpg"
    assert p.description == "A soft, midweight merino sweater & everyday layer."


def test_graph_with_type_list_and_image_object():
    p = parse.parse_product(load("graph_product.html"), "https://denim.example/jeans")
    assert p.name == "Slim Fit Selvedge Jeans"
    assert p.brand == "Denim Depot"
    assert p.color_text == "Indigo"
    assert p.image_url == "https://cdn.denim.example/img/jeans-indigo.jpg"


def test_open_graph_fallback():
    p = parse.parse_product(load("og_only.html"), "https://coastline.example/p/1")
    assert p.name == "Linen Camp Shirt"
    assert p.brand == "Coastline"
    assert p.color_text == "Sand"
    assert p.image_url == "https://images.coastline.example/shirts/camp-sand.jpg"
    assert p.description == "Breezy linen shirt with a camp collar."


def test_shopify_product_group():
    p = parse.parse_product(load("shopify_style.html"), "https://peak.example/products/x")
    assert p.name == "Trail Runner Sneaker"
    assert p.brand == "Peak Footwear Co"
    assert p.image_url == "https://peak.example/cdn/shop/files/trail-runner.jpg?v=1&width=1920"
    assert p.color_text == "Black"  # from the first variant


def test_top_level_list_and_brand_list_and_og_image_fill_in():
    p = parse.parse_product(load("list_jsonld.html"), "https://nord.example/coat")
    assert p.name == "Wool Overcoat"
    assert p.brand == "Atelier Nord"
    assert p.color_text == "Camel"
    assert p.image_url == "https://nord.example/assets/og/overcoat.jpg"


def test_article_is_not_a_product():
    with pytest.raises(parse.NotAProduct):
        parse.parse_product(load("article.html"), "https://blog.example/post")


def test_broken_jsonld_is_ignored():
    html = (
        '<script type="application/ld+json">{not json</script>'
        '<meta property="og:type" content="product"><meta property="og:title" content="Cap">'
    )
    assert parse.parse_product(html, "https://x.example/").name == "Cap"


def test_empty_page():
    with pytest.raises(parse.NotAProduct):
        parse.parse_product("<html></html>", "https://x.example/")


def test_non_http_image_dropped():
    html = (
        '<script type="application/ld+json">'
        '{"@type":"Product","name":"Belt","image":"javascript:alert(1)"}</script>'
    )
    assert parse.parse_product(html, "https://x.example/").image_url is None
