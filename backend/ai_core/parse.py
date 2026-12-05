"""Extract product details from a store page.

1. schema.org Product / ProductGroup in <script type="application/ld+json">
   (handles @graph, top-level lists, @type arrays, brand as string/object/list,
   image as string/list/ImageObject, color, and variant colors).
2. Open Graph fallback: og:title, og:image, og:type=product, product:brand, product:color.
Missing fields in (1) are filled from (2). Relative image URLs are made absolute.
"""

from __future__ import annotations

import html as htmllib
import json
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

_PRODUCT_TYPES = {"product", "productgroup", "individualproduct", "productmodel"}
_MAX_SCRIPTS = 50


class NotAProduct(Exception):
    """The page has no product name."""


@dataclass
class ProductInfo:
    name: str
    brand: str | None
    color_text: str | None
    image_url: str | None
    description: str | None


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts: list[str] = []
        self.meta: dict[str, str] = {}
        self._in_ld = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "script" and "ld+json" in a.get("type", "").lower():
            self._in_ld = True
            self._buf = []
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").strip().lower()
            if key and key not in self.meta and a.get("content"):
                self.meta[key] = a["content"].strip()

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            if len(self.scripts) < _MAX_SCRIPTS:
                self.scripts.append("".join(self._buf))

    def handle_data(self, data):
        if self._in_ld:
            self._buf.append(data)


def _clean(value: Any, limit: int = 500) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("name")
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        return None
    text = " ".join(htmllib.unescape(str(value)).split())
    return text[:limit] or None


def _image(value: Any) -> str | None:
    if isinstance(value, list):
        for v in value:
            got = _image(v)
            if got:
                return got
        return None
    if isinstance(value, dict):
        return _image(value.get("url") or value.get("contentUrl"))
    if isinstance(value, str) and value.strip():
        return htmllib.unescape(value.strip())
    return None


def _types(node: dict) -> set[str]:
    t = node.get("@type")
    items = t if isinstance(t, list) else [t]
    return {str(x).lower().rsplit("/", 1)[-1] for x in items if x}


def _walk(node: Any, depth: int = 0):
    """Yield every dict in a JSON-LD tree (bounded depth)."""
    if depth > 8:
        return
    if isinstance(node, list):
        for x in node:
            yield from _walk(x, depth + 1)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "mainEntity", "itemListElement", "item"):
            if key in node:
                yield from _walk(node[key], depth + 1)


def _absolute(url: str | None, base: str) -> str | None:
    if not url:
        return None
    full = urljoin(base, url)
    if urlsplit(full).scheme not in ("http", "https"):
        return None
    return full[:2048]


def _from_jsonld(scripts: list[str]) -> dict | None:
    for raw in scripts:
        try:
            data = json.loads(raw.strip(), strict=False)
        except ValueError:
            continue
        for node in _walk(data):
            if not (_types(node) & _PRODUCT_TYPES):
                continue
            name = _clean(node.get("name"), 200)
            if not name:
                continue
            color = _clean(node.get("color"), 100)
            if not color:
                variants = node.get("hasVariant")
                if isinstance(variants, dict):
                    variants = [variants]
                for v in variants if isinstance(variants, list) else []:
                    if isinstance(v, dict) and (color := _clean(v.get("color"), 100)):
                        break
            return {
                "name": name,
                "brand": _clean(node.get("brand"), 100),
                "color_text": color,
                "image_url": _image(node.get("image")),
                "description": _clean(node.get("description"), 1000),
            }
    return None


def _from_og(meta: dict[str, str]) -> dict:
    og_type = meta.get("og:type", "").lower()
    is_product = og_type in ("product", "og:product", "product.item", "product.group") or any(
        k.startswith("product:") for k in meta
    )
    return {
        "is_product": is_product,
        "name": _clean(meta.get("og:title"), 200),
        "brand": _clean(meta.get("product:brand") or meta.get("og:brand"), 100),
        "color_text": _clean(meta.get("product:color"), 100),
        "image_url": meta.get("og:image:secure_url") or meta.get("og:image") or None,
        "description": _clean(meta.get("og:description"), 1000),
    }


def parse_product(html: str, page_url: str) -> ProductInfo:
    collector = _Collector()
    try:
        collector.feed(html)
        collector.close()
    except Exception:  # noqa: BLE001,S110 - malformed HTML: use what we collected
        pass
    og = _from_og(collector.meta)
    data = _from_jsonld(collector.scripts)
    if data is None:
        if not og["is_product"] or not og["name"]:
            raise NotAProduct("No product data found on this page.")
        data = {k: og[k] for k in ("name", "brand", "color_text", "image_url", "description")}
    else:
        for key in ("brand", "color_text", "image_url", "description"):
            if not data.get(key):
                data[key] = og.get(key)
    if not data.get("name"):
        raise NotAProduct("No product data found on this page.")
    return ProductInfo(
        name=data["name"],
        brand=data["brand"],
        color_text=data["color_text"],
        image_url=_absolute(data["image_url"], page_url),
        description=data["description"],
    )
