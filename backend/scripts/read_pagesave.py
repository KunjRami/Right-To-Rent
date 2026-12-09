"""
Housing.com saved-page reader.

Flow:
1. Fetch the Housing.com search page using your existing URL, HEADERS and COOKIES.
2. Save response HTML to pagesave.html ONLY when status_code == 200.
3. Run this parser to read property data from pagesave.html.

Install:
    pip install beautifulsoup4

Run:
    python read_pagesave.py
"""

import json
import re
import csv
from pathlib import Path
from datetime import datetime, timezone

from bs4 import BeautifulSoup

PAGE_FILE = Path(__file__).with_name("pagesave.html")
OUTPUT_JSON = Path(__file__).with_name("properties.json")
OUTPUT_CSV = Path(__file__).with_name("properties.csv")


def walk_json(value):
    """Yield every dictionary nested inside JSON objects/lists."""
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def normalize_types(value):
    if isinstance(value, list):
        return value
    return [value] if value else []


def first_image(item):
    value = item.get("image") or item.get("photo")
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def extract_bhk(text):
    match = re.search(r"\b(\d+)\s*BHK\b", text or "", re.I)
    return int(match.group(1)) if match else None


def extract_area(text):
    match = re.search(r"\b([\d,]+)\s*(?:sq\.?\s*ft|sqft|square\s*feet)\b", text or "", re.I)
    return int(match.group(1).replace(",", "")) if match else None


def extract_property(item):
    offers = item.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}

    geo = item.get("geo") or {}
    seller_data = offers.get("seller") or []
    if isinstance(seller_data, dict):
        seller_data = [seller_data]
    seller = seller_data[0] if seller_data else {}

    title = item.get("name") or ""
    url = item.get("url") or offers.get("url") or ""
    combined_text = f"{title} {url}"

    return {
        "title": title,
        "property_type": next(
            (t for t in normalize_types(item.get("@type")) if t not in ("Product",)),
            ""
        ),
        "rent": offers.get("price"),
        "currency": offers.get("priceCurrency") or "",
        "bhk": extract_bhk(combined_text),
        "area_sqft": extract_area(combined_text),
        "address": item.get("address") or geo.get("address") or "",
        "locality": (item.get("containedInPlace") or {}).get("name", ""),
        "latitude": geo.get("latitude"),
        "longitude": geo.get("longitude"),
        "image": first_image(item),
        "seller": seller.get("name") or "",
        "availability": offers.get("availability") or "",
        "source_url": url,
        "scraped_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def read_saved_page():
    if not PAGE_FILE.exists():
        raise FileNotFoundError(
            f"Saved page not found: {PAGE_FILE}. "
            "Save the successful HTTP 200 response as pagesave.html first."
        )

    html = PAGE_FILE.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")

    records_by_url = {}

    # Housing.com embeds listing data in JSON-LD script blocks.
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text(strip=True)
        if not raw_json:
            continue

        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError:
            continue

        for node in walk_json(payload):
            types = normalize_types(node.get("@type"))
            if "Product" not in types and "Apartment" not in types:
                continue

            record = extract_property(node)
            if not record["source_url"]:
                continue

            # Deduplicate the same listing if it appears in more than one JSON-LD block.
            records_by_url[record["source_url"]] = record

    records = list(records_by_url.values())
    if not records:
        raise RuntimeError(
            "No property records were extracted from pagesave.html. "
            "The page may have changed or the response may not contain listing JSON-LD."
        )

    return records


def save_outputs(records):
    # Write output files only after at least one valid property has been extracted.
    OUTPUT_JSON.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    fieldnames = list(records[0].keys())
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    properties = read_saved_page()
    save_outputs(properties)

    print(f"Successfully extracted {len(properties)} unique properties.")
    print(f"JSON saved to: {OUTPUT_JSON}")
    print(f"CSV saved to:  {OUTPUT_CSV}")
    print("\nFirst property:")
    print(json.dumps(properties[0], ensure_ascii=False, indent=2))
