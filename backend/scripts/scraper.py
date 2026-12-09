# import requests
# import json
# import csv
# import os
# import time

# from bs4 import BeautifulSoup
# from datetime import datetime
# from urllib.parse import urlparse

# OUTPUT_DIR = "output"

# HEADERS = {
#     "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
#     "Accept": "text/html,application/xhtml+xml"
# }


# def extract_structured_data(soup):
#     records = []

#     for script in soup.find_all("script", type="application/ld+json"):
#         try:
#             data = json.loads(script.string or script.get_text())

#             if isinstance(data, list):
#                 records.extend(data)

#             elif isinstance(data, dict):
#                 if "@graph" in data:
#                     records.extend(data["@graph"])
#                 else:
#                     records.append(data)

#         except (json.JSONDecodeError, TypeError):
#             continue

#     return records


# def normalize_record(item, url):

#     address = item.get("address", {})

#     if isinstance(address, str):
#         address = {"streetAddress": address}

#     return {
#         "title": item.get("name"),
#         "description": item.get("description"),
#         "address": address.get("streetAddress"),
#         "locality": address.get("addressLocality"),
#         "city": address.get("addressRegion"),
#         "rent": None,
#         "bedrooms": None,
#         "bathrooms": None,
#         "area": None,
#         "property_type": item.get("@type"),
#         "source": "Housing.com",
#         "source_url": url,
#         "collected_at": datetime.now().isoformat()
#     }


# def scrape_page(url):

#     parsed = urlparse(url)

#     if parsed.scheme != "https" or parsed.hostname not in (
#         "housing.com", "www.housing.com"
#     ):
#         raise ValueError("Enter a valid Housing.com HTTPS URL.")

#     response = requests.get(
#         url,
#         headers=HEADERS,
#         timeout=20
#     )

#     response.raise_for_status()

#     soup = BeautifulSoup(response.text, "lxml")

#     structured_data = extract_structured_data(soup)

#     properties = []

#     for item in structured_data:

#         if not isinstance(item, dict):
#             continue

#         record = normalize_record(item, url)

#         if record["title"]:
#             properties.append(record)

#     return properties


# def save_data(properties):

#     os.makedirs(OUTPUT_DIR, exist_ok=True)

#     json_path = os.path.join(OUTPUT_DIR, "properties.json")
#     csv_path = os.path.join(OUTPUT_DIR, "properties.csv")

#     existing = []

#     if os.path.exists(json_path):
#         with open(json_path, "r", encoding="utf-8") as file:
#             existing = json.load(file)

#     existing_urls = {
#         (p["source_url"], p["title"])
#         for p in existing
#     }

#     added = 0

#     for property_data in properties:

#         key = (
#             property_data["source_url"],
#             property_data["title"]
#         )

#         if key not in existing_urls:
#             existing.append(property_data)
#             existing_urls.add(key)
#             added += 1

#     with open(json_path, "w", encoding="utf-8") as file:
#         json.dump(existing, file, indent=4, ensure_ascii=False)

#     if existing:
#         with open(csv_path, "w", newline="", encoding="utf-8-sig") as file:

#             writer = csv.DictWriter(
#                 file,
#                 fieldnames=existing[0].keys()
#             )

#             writer.writeheader()
#             writer.writerows(existing)

#     print(f"\nNew properties: {added}")
#     print(f"Total properties: {len(existing)}")
#     print(f"JSON: {json_path}")
#     print(f"CSV: {csv_path}")


# def main():

#     print("=" * 50)
#     print("       HOUSING.COM PROPERTY COLLECTOR")
#     print("=" * 50)

#     url = input("\nEnter Housing.com rental listing URL: ").strip()

#     try:

#         print("\nConnecting to Housing.com...")

#         properties = scrape_page(url)

#         print(f"Extracted records: {len(properties)}")

#         if properties:
#             save_data(properties)
#         else:
#             print(
#                 "No structured property records found. "
#                 "The page may use JavaScript rendering or "
#                 "may not expose listing metadata."
#             )

#     except requests.RequestException as error:
#         print(f"Request error: {error}")

#     except Exception as error:
#         print(f"Error: {error}")


# if __name__ == "__main__":
#     main()


import requests
import json
import csv
import re
import time
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from pathlib import Path


# ==========================================
# CONFIGURATION
# ==========================================

URL = "https://housing.com/rent/search-E2b410"

PARAMS = {
    "gclid": "Cj0KCQiAw8TYBhCLARIsAORGCx6qM8Gxc4vRWGbcj0Qyp8TJ6Z4NyHJ1vj6ag2g4LmKDAflgQBm0Su0aApFsEALw_wcB",
    "utm_campaign": "Rent_PerfMax_Citywise_Pan_India",
    "utm_source": "google_adwords",
}

HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "accept-language": "en-GB,en-US;q=0.9,en;q=0.8",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "referer": "https://www.google.com/",
    "sec-ch-ua": '"Chromium";v="158", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
    "upgrade-insecure-requests": "1",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/158.0.0.0 Safari/537.36"
    ),
}

OUTPUT_DIR = Path("housing_output")
OUTPUT_DIR.mkdir(exist_ok=True)


# ==========================================
# STEP 1: FETCH PAGE
# ==========================================

def fetch_page():

    print("\nSending request to Housing.com...")

    try:
        response = requests.get(
            URL,
            params=PARAMS,
            headers=HEADERS,
            timeout=30
        )

        print("HTTP Status:", response.status_code)

        # Only process successful HTTP 200 responses.
        if response.status_code != 200:
            print("Request unsuccessful. No data will be saved.")
            return None

        print("HTTP 200 OK received.")
        return response.text

    except requests.RequestException as error:
        print("Request failed:", error)
        return None


# ==========================================
# STEP 2: EXTRACT JSON-LD
# ==========================================

def extract_json_ld(html):

    soup = BeautifulSoup(html, "html.parser")

    scripts = soup.find_all(
        "script",
        type="application/ld+json"
    )

    extracted_objects = []

    for script in scripts:

        if not script.string and not script.get_text(strip=True):
            continue

        try:
            data = json.loads(
                script.string or script.get_text()
            )

            if isinstance(data, list):
                extracted_objects.extend(data)

            elif isinstance(data, dict):
                extracted_objects.append(data)

        except json.JSONDecodeError:
            print("Skipping invalid JSON-LD block.")

    return extracted_objects


# ==========================================
# STEP 3: NORMALIZE PROPERTY DATA
# ==========================================

def get_nested_location(location):

    locality = ""
    city = ""

    current = location

    while isinstance(current, dict):

        name = current.get("name", "")

        if not locality and name:
            locality = name

        elif locality and not city and name:
            city = name

        current = current.get("containedInPlace")

    return locality, city


def extract_property(item):

    property_types = item.get("@type", [])

    if isinstance(property_types, str):
        property_types = [property_types]

    if "Product" not in property_types:
        return None

    offers = item.get("offers", {})
    geo = item.get("geo", {})

    locality, city = get_nested_location(
        item.get("containedInPlace", {})
    )

    title = item.get("name", "")

    property_url = (
        item.get("url")
        or offers.get("url", "")
    )

    # Extract bedrooms and area from title/URL.
    bhk_match = re.search(
        r"(\d+)\s*BHK",
        title,
        re.IGNORECASE
    )

    area_match = re.search(
        r"/rent/\d+-(\d+)-sqft",
        property_url,
        re.IGNORECASE
    )

    seller = offers.get("seller", [])

    seller_name = ""

    if isinstance(seller, list) and seller:
        seller_name = seller[0].get("name", "")

    elif isinstance(seller, dict):
        seller_name = seller.get("name", "")

    return {
        "title": title,
        "property_type": ", ".join(property_types),
        "rent": offers.get("price"),
        "currency": offers.get("priceCurrency"),
        "bedrooms": int(bhk_match.group(1)) if bhk_match else None,
        "area_sqft": int(area_match.group(1)) if area_match else None,
        "address": item.get("address", ""),
        "locality": locality,
        "city": city,
        "latitude": geo.get("latitude"),
        "longitude": geo.get("longitude"),
        "image": item.get("image", ""),
        "photo": item.get("photo", ""),
        "seller": seller_name,
        "availability": offers.get("availability", ""),
        "source": "Housing.com",
        "source_url": property_url,
        "collected_at": datetime.now(timezone.utc).isoformat()
    }


# ==========================================
# STEP 4: PROCESS LISTINGS
# ==========================================

def process_listings(json_objects):

    properties = []
    seen_urls = set()

    total_listings = None
    listing_urls = []

    for item in json_objects:

        if item.get("@type") == "ItemList":

            total_listings = item.get("numberOfItems")

            for element in item.get("itemListElement", []):
                listing_urls.append(element.get("url"))

        property_data = extract_property(item)

        if property_data:

            source_url = property_data["source_url"]

            if source_url and source_url not in seen_urls:
                seen_urls.add(source_url)
                properties.append(property_data)

    print("\nReported Housing.com listings:", total_listings)
    print("Listing URLs in ItemList:", len(listing_urls))
    print("Property records extracted:", len(properties))

    return properties, listing_urls


# ==========================================
# STEP 5: SAVE EXTRACTED DATA
# ==========================================

def save_json(properties):

    file_path = OUTPUT_DIR / "housing_properties.json"

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(
            properties,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("JSON saved:", file_path)


def save_csv(properties):

    if not properties:
        print("No property records to save.")
        return

    file_path = OUTPUT_DIR / "housing_properties.csv"

    with open(
        file_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=properties[0].keys()
        )

        writer.writeheader()
        writer.writerows(properties)

    print("CSV saved:", file_path)


# ==========================================
# MAIN
# ==========================================

def main():

    html = fetch_page()

    # Stop if HTTP status is not 200.
    if html is None:
        return

    print("\nExtracting JSON-LD data...")

    json_objects = extract_json_ld(html)

    if not json_objects:
        print("No JSON-LD data found. Nothing will be saved.")
        return

    properties, listing_urls = process_listings(
        json_objects
    )

    if not properties:
        print("No property records extracted. Nothing will be saved.")
        return

    save_json(properties)
    save_csv(properties)

    print("\nScraping completed successfully.")
    print("Total extracted properties:", len(properties))


if __name__ == "__main__":
    main()