"""Read standard USD list prices from the published provider tables and plan cards."""

import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from html.parser import HTMLParser

import httpx


class SourceError(ValueError):
    pass


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def visible(html):
    parser = VisibleText()
    parser.feed(html)
    return " ".join(" ".join(parser.parts).split())


def unique(pattern, text):
    amounts = {Decimal(n) for n in re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)}
    if len(amounts) != 1:
        raise ValueError("Expected one published USD price")
    return amounts.pop()


USD = r"\$\s*(\d+(?:\.\d+)?)"


def standard_price(name, page):
    if name.startswith("gpt-"):

        def rate(label):
            return unique(r"^\|\s*" + label + r"\s*\|\s*" + USD + r"\s*\|\s*1M tokens\s*\|", page)

        return {"input_usd": rate("Input"), "output_usd": rate("Output")}
    if name.startswith("claude-"):
        # Other tables on this page describe cache, batch and long-context discounts.
        header = re.search(r"^\| Model \| Base input tokens .*?\| Output tokens \|\s*$", page, re.MULTILINE)
        if not header:
            raise ValueError("Missing base-price table")
        table = page[header.end() :].strip().split("\n\n", 1)[0]
        family, major, minor = name.split("-")[1:]
        label = re.escape(f"Claude {family.title()} {major}.{minor}")
        row = re.search(r"^\|\s*" + label + r"\s*\|(.+?)\|\s*$", table, re.MULTILINE)
        if not row:
            raise ValueError("Missing model row")
        cells = row.group(1).split("|")
        rate = r"^\s*" + USD + r"\s*/\s*MTok\s*$"
        return {"input_usd": unique(rate, cells[0]), "output_usd": unique(rate, cells[-1])}
    if name == "ChatGPT Plus":
        rate = unique(r"\bPrice\s*:\s*" + USD + r"\s*/\s*month\s*\(billed monthly\)", visible(page))
    else:
        plan = name.removeprefix("Claude ")
        card = re.search(
            r"\b" + re.escape(plan) + r"\s+For\s+[^$]{1,100}(\$.{1,220}?)\s+Try Claude\b", visible(page)
        )
        if not card:
            raise ValueError("Missing monthly plan card")
        pattern = USD + (r"\s+if billed monthly" if plan == "Pro" else r"\s+Per month\s*$")
        rate = unique(pattern, card.group(1))
    return {"monthly_usd": rate}


def published_rates(catalog):
    # Only the URLs in the shipped catalog are fetched. Facility-entered source references are display data.
    urls = {item["source"]: item["source"] + (".md" if item["kind"] == "model" else "") for item in catalog}

    def read(source):
        try:
            reply = httpx.get(
                urls[source], timeout=8, follow_redirects=True, headers={"Accept-Language": "en"}
            )
            reply.raise_for_status()
            return reply.text
        except httpx.HTTPError as exc:
            raise SourceError(source) from exc

    with ThreadPoolExecutor(max_workers=5) as pool:
        pages = dict(zip(urls, pool.map(read, urls), strict=True))
    for item in catalog:
        try:
            rates = standard_price(item["name"], pages[item["source"]])
        except (ValueError, ArithmeticError) as exc:
            raise SourceError(item["name"] + " · " + item["source"]) from exc
        yield {k: item[k] for k in ("kind", "name", "source")} | rates
