import json
import re
import time
import logging
from html.parser import HTMLParser
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from typing import Any

import requests
from pymongo import MongoClient, ASCENDING


# ============================================================
# CONFIGURATION
# ============================================================

MONGO_URI = "mongodb://localhost:27017/"
DATABASE_NAME = "righttorent"

SOURCE_COLLECTION = "pl"
TARGET_COLLECTION = "pdp"

SCRAPE_DO_URL = "https://api.scrape.do/"
TOKEN_FILE = Path(
    r"C:\Users\ADMIN\OneDrive\Desktop\kunj_scrapedo.txt"
)

REQUEST_TIMEOUT = 90
REQUEST_DELAY = 3

# Every PDP gets its own saved HTML file. This prevents one listing
# from overwriting another listing's PageSave.
PAGESAVE_DIR = Path(__file__).resolve().parent / "pagesave"

HOUSING_IMAGE_HOST_SUFFIX = "housingcdn.com"


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger(__name__)


# ============================================================
# DATABASE
# ============================================================

mongo_client = MongoClient(MONGO_URI)
db = mongo_client[DATABASE_NAME]

pl_collection = db[SOURCE_COLLECTION]
pdp_collection = db[TARGET_COLLECTION]

pdp_collection.create_index(
    [("source_property_id", ASCENDING)],
    unique=True
)


# ============================================================
# SCRAPE.DO TOKEN
# ============================================================

def load_scrape_token() -> str:
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(
            f"Scrape.do token file not found: {TOKEN_FILE}"
        )

    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("Scrape.do token file is empty.")

    return token


SCRAPE_DO_TOKEN = load_scrape_token()


# ============================================================
# FETCH + PAGESAVE
# ============================================================

def fetch_pdp_html(url: str) -> str:
    """Fetch a PDP using Scrape.do. Never log the request URL/token."""
    response = requests.get(
        SCRAPE_DO_URL,
        params={"token": SCRAPE_DO_TOKEN, "url": url},
        timeout=REQUEST_TIMEOUT
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Scrape.do returned HTTP {response.status_code}"
        )

    html = response.text
    if not html or not html.strip():
        raise RuntimeError("Scrape.do returned an empty HTML response.")

    return html


def save_pagesave_html(html: str, listing_id: str) -> Path:
    """
    Save the complete HTTP 200 response before parsing it.
    File: backend/scripts/pagesave/<listing_id>.html
    """
    PAGESAVE_DIR.mkdir(parents=True, exist_ok=True)

    # listing_id is expected to be numeric, but sanitize it before
    # using it as a filename.
    safe_id = re.sub(r"[^0-9A-Za-z_-]", "", str(listing_id))
    if not safe_id:
        raise ValueError("Cannot create PageSave filename: invalid listing ID.")

    destination = PAGESAVE_DIR / f"{safe_id}.html"
    temporary = destination.with_suffix(".html.tmp")

    temporary.write_text(html, encoding="utf-8", errors="replace")
    temporary.replace(destination)

    if not destination.exists() or destination.stat().st_size == 0:
        raise IOError(f"PageSave file was not written correctly: {destination}")

    return destination


# ============================================================
# INITIAL STATE EXTRACTION
# ============================================================

def extract_initial_state(html: str) -> dict:
    pattern = (
        r'window\.__INITIAL_STATE__\s*=\s*'
        r'JSON\.parse\(("(?:\\.|[^"\\])*")\)'
    )
    match = re.search(pattern, html, re.DOTALL)

    if not match:
        raise ValueError(
            "window.__INITIAL_STATE__ was not found in saved PDP HTML."
        )

    decoded_string = json.loads(match.group(1))
    state = json.loads(decoded_string)

    if not isinstance(state, dict):
        raise ValueError("Invalid INITIAL_STATE structure.")

    return state


# ============================================================
# HELPERS
# ============================================================

def safe_get(data: Any, *keys, default=None):
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key)
        elif isinstance(current, list) and isinstance(key, int):
            current = current[key] if len(current) > key else None
        else:
            return default

        if current is None:
            return default

    return current


def extract_feature_map(features):
    result = {}

    if isinstance(features, dict):
        for key, value in features.items():
            if isinstance(value, dict):
                label = value.get("label") or value.get("name") or key
                result[label] = value.get("value") or value.get("displayValue")
            else:
                result[key] = value

    elif isinstance(features, list):
        for item in features:
            if not isinstance(item, dict):
                continue

            label = item.get("label") or item.get("name") or item.get("title")
            value = (
                item.get("value")
                or item.get("displayValue")
                or item.get("description")
            )
            if label:
                result[label] = value

    return result


def extract_amenities(items):
    result = []
    if not isinstance(items, list):
        return result

    for item in items:
        if not isinstance(item, dict):
            continue

        result.append({
            "label": item.get("label") or item.get("name"),
            "count": item.get("count"),
            "icon": item.get("icon")
        })

    return result


def extract_listing_id(url: str, details: dict):
    listing_id = details.get("listingId")
    if listing_id:
        return str(listing_id)

    match = re.search(r"/rent/(\d+)", url)
    return match.group(1) if match else None


def parse_amount(value):
    if value is None:
        return None

    if isinstance(value, (int, float)):
        return value

    digits = re.sub(r"[^\d.]", "", str(value))
    if not digits:
        return None

    try:
        return float(digits) if "." in digits else int(digits)
    except ValueError:
        return None


# ============================================================
# IMAGE EXTRACTION
# ============================================================

class PageImageParser(HTMLParser):
    """Collect image candidates from img/source and OpenGraph metadata."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag in ("img", "source"):
            descriptive_attrs = " ".join(
                str(attrs.get(key, ""))
                for key in ("alt", "title", "class", "id", "data-testid")
            ).lower()

            # Avoid collecting seller/agent avatars and site branding from
            # the page chrome when scanning ordinary HTML image elements.
            if any(term in descriptive_attrs for term in (
                "avatar", "profile", "seller", "agent", "broker",
                "logo", "icon", "qr-code", "appstore", "playstore"
            )):
                return

            for key in ("src", "data-src", "data-original", "data-lazy-src"):
                value = attrs.get(key)
                if value:
                    self.urls.append(value)

            for key in ("srcset", "data-srcset"):
                value = attrs.get(key)
                if value:
                    for candidate in value.split(","):
                        candidate_url = candidate.strip().split(" ")[0]
                        if candidate_url:
                            self.urls.append(candidate_url)

        if tag == "meta":
            prop = (attrs.get("property") or attrs.get("name") or "").lower()
            if prop in ("og:image", "twitter:image", "twitter:image:src"):
                value = attrs.get("content")
                if value:
                    self.urls.append(value)


def normalize_image_url(value: str, page_url: str):
    if not isinstance(value, str):
        return None

    value = value.strip().replace("\\u002F", "/").replace("\\/", "/")
    if not value or value.startswith(("data:", "blob:", "javascript:")):
        return None

    if value.startswith("//"):
        value = "https:" + value
    else:
        value = urljoin(page_url, value)

    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()

    # Only accept Housing CDN images. This excludes seller avatars hosted
    # on unrelated services and unrelated third-party page assets.
    if not (host == HOUSING_IMAGE_HOST_SUFFIX or host.endswith("." + HOUSING_IMAGE_HOST_SUFFIX)):
        return None

    path = parsed.path.lower()

    # Housing property photographs are served from the filesystem image
    # path (commonly /v0/fs/...). Exclude app icons, logos and UI assets.
    if "/v0/fs/" not in path and not re.search(
        r"\.(?:jpe?g|png|webp)(?:$)", path, re.I
    ):
        return None

    excluded_terms = (
        "logo", "profile", "avatar", "agent", "broker", "seller",
        "playstore", "appstore", "qr-code", "icon", "placeholder"
    )
    if any(term in path for term in excluded_terms):
        return None

    # Remove query strings only for deduplication stability? Keep the
    # original query string because the CDN may use it for image variants.
    return value


def extract_images_from_state(value, page_url: str):
    """
    Walk INITIAL_STATE recursively. Collect URLs only from image-related
    fields, so seller/profile metadata and unrelated URLs are not swept up.
    """
    found = []
    image_key_pattern = re.compile(
        r"(image|photo|gallery|media|picture|thumbnail|cover)", re.I
    )

    def collect_strings(node, key_context=""):
        # Do not descend into seller/agent/profile branches even if they
        # contain fields named image, photo or url.
        if re.search(r"(seller|agent|broker|profile|avatar|owner)", key_context, re.I):
            return

        if isinstance(node, str):
            if image_key_pattern.search(key_context):
                normalized = normalize_image_url(node, page_url)
                if normalized:
                    found.append(normalized)
            return

        if isinstance(node, list):
            for child in node:
                collect_strings(child, key_context)
            return

        if isinstance(node, dict):
            for key, child in node.items():
                # URL fields nested inside an image object are valid too.
                next_context = f"{key_context} {key}"
                if isinstance(child, str) and key.lower() in (
                    "url", "src", "original", "originalurl", "imageurl",
                    "large", "medium", "small"
                ):
                    next_context += " image"
                collect_strings(child, next_context)

    collect_strings(value)
    return found


def extract_images(html: str, state: dict, details: dict, page_url: str):
    candidates = []

    # 1. INITIAL_STATE image/gallery fields (main source for PDP gallery).
    candidates.extend(extract_images_from_state(state, page_url))

    # 2. PDP HTML image tags and OpenGraph image metadata.
    parser = PageImageParser()
    parser.feed(html)

    for raw_url in parser.urls:
        normalized = normalize_image_url(raw_url, page_url)
        if normalized:
            candidates.append(normalized)

    # 3. JSON-LD image/photo values, if present.
    for match in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.I | re.S
    ):
        try:
            payload = json.loads(match.group(1).strip())
        except (json.JSONDecodeError, TypeError):
            continue
        candidates.extend(extract_images_from_state(payload, page_url))

    # Stable de-duplication.
    unique = []
    seen = set()
    for url in candidates:
        if url not in seen:
            seen.add(url)
            unique.append({
                "src": url,
                "alt": None,
                "caption": None,
                "tag": "property"
            })

    return unique


# ============================================================
# PROPERTY PARSER
# ============================================================

def parse_property(state: dict, source_record: dict, html: str):
    property_details = state.get("propertyDetails", {})
    details = property_details.get("details", {})

    if not details:
        raise ValueError(
            "propertyDetails.details is missing from INITIAL_STATE."
        )

    source_url = source_record.get("source_url")
    if not source_url:
        raise ValueError("Source record has no source_url.")

    listing_id = extract_listing_id(source_url, details)
    if not listing_id:
        raise ValueError("Could not determine property listing ID.")

    address_data = details.get("address") or {}
    built_up_area = details.get("builtUpArea") or {}
    display_price = details.get("displayPrice") or {}

    sellers = details.get("sellers") or []
    seller_name = (
        sellers[0].get("name")
        if sellers and isinstance(sellers[0], dict)
        else None
    )

    feature_map = extract_feature_map(details.get("featureAndConfig"))
    additional_features = extract_feature_map(details.get("features"))
    cleanup_features = extract_feature_map(details.get("npCleanupFeatures"))

    flat_amenities = extract_amenities(details.get("flatAmenities"))
    society_amenities = extract_amenities(details.get("societyAmenities"))

    images = extract_images(html, state, details, source_url)

    coordinates = details.get("coords") or []
    latitude = longitude = None
    if isinstance(coordinates, (list, tuple)) and len(coordinates) >= 2:
        try:
            latitude = float(coordinates[0])
            longitude = float(coordinates[1])
        except (TypeError, ValueError):
            pass

    meta = state.get("meta") or {}

    document = {
        "source_property_id": listing_id,
        "source_url": source_url,
        "source_platform": "Housing.com",

        "title": details.get("title"),
        "description": safe_get(details, "description", "overviewDescription"),
        "property_type": (
            source_record.get("property_type") or details.get("propertyType")
        ),
        "rent": parse_amount(details.get("price")),
        "currency": source_record.get("currency", "INR"),
        "bhk": (
            safe_get(details, "propertyInformation", "bedrooms")
            or source_record.get("bhk")
        ),
        "area": {
            "value": built_up_area.get("value"),
            "unit": built_up_area.get("unit")
        },
        "address": address_data.get("address"),
        "locality": (
            safe_get(meta, "polygon", "name")
            or source_record.get("locality")
        ),
        "city": (
            safe_get(meta, "selectedCity", "name")
            or source_record.get("city")
        ),
        "latitude": latitude,
        "longitude": longitude,

        "pricing": {
            "rent": parse_amount(details.get("price")),
            "deposit": parse_amount(display_price.get("displayDeposit")),
            "maintenance": parse_amount(display_price.get("displayMaintenance")),
            "brokerage": parse_amount(display_price.get("displayBrokerage")),
            "display_deposit": display_price.get("displayDeposit"),
            "display_maintenance": display_price.get("displayMaintenance"),
            "display_brokerage": display_price.get("displayBrokerage")
        },

        "specifications": {
            "bedrooms": safe_get(details, "propertyInformation", "bedrooms"),
            "bathrooms": safe_get(details, "propertyInformation", "bathrooms"),
            "parking": safe_get(details, "propertyInformation", "parking"),
            "features": feature_map,
            "additional_features": additional_features,
            "cleanup_features": cleanup_features
        },

        "flat_amenities": flat_amenities,
        "society_amenities": society_amenities,
        "images": images,

        "seller": {"name": seller_name},

        "listing_status": details.get("status"),
        "is_active": details.get("isActiveProperty"),
        "highlights": details.get("highlights") or [],
        "available_from": (
            cleanup_features.get("Available From")
            or cleanup_features.get("availableFrom")
        ),
        "property_updated_at": details.get("updatedAt"),

        "source_listing": {
            "title": source_record.get("title"),
            "property_type": source_record.get("property_type"),
            "rent": source_record.get("rent"),
            "bhk": source_record.get("bhk"),
            "area_sqft": source_record.get("area_sqft"),
            "address": source_record.get("address"),
            "locality": source_record.get("locality"),
            "city": source_record.get("city")
        },

        "pagesave_path": None,  # Set by process_property after PageSave.
        "verified": False,
        "demo": False,
        "scraped_at_utc": datetime.now(timezone.utc).isoformat()
    }

    return document


# ============================================================
# PROCESS ONE PROPERTY
# ============================================================

def process_property(record):
    record_id = record["_id"]
    source_url = record.get("source_url")
    listing_id_match = re.search(r"/rent/(\d+)", source_url or "")
    listing_id = listing_id_match.group(1) if listing_id_match else None

    try:
        if not source_url:
            raise ValueError("Missing source_url.")
        if not listing_id:
            raise ValueError("Could not extract numeric listing ID from source_url.")

        logger.info("Fetching property ID: %s", listing_id)

        # Fetch through Scrape.do.
        html = fetch_pdp_html(source_url)

        # CRITICAL: PageSave immediately after HTTP 200, before parsing.
        saved_html_path = save_pagesave_html(html, listing_id)
        logger.info(
            "PAGESAVE OK | ID: %s | File: %s | Bytes: %s",
            listing_id,
            saved_html_path,
            saved_html_path.stat().st_size
        )

        # Parse the exact saved response, not a separate/unpersisted string.
        saved_html = saved_html_path.read_text(
            encoding="utf-8",
            errors="replace"
        )
        state = extract_initial_state(saved_html)
        document = parse_property(state, record, saved_html)
        document["pagesave_path"] = str(saved_html_path)

        # Save PDP first. Only after this succeeds, mark PL as done.
        pdp_collection.update_one(
            {"source_property_id": document["source_property_id"]},
            {"$set": document},
            upsert=True
        )

        pl_collection.update_one(
            {"_id": record_id},
            {
                "$set": {
                    "pdp_status": "done",
                    "pdp_error": None,
                    "pdp_completed_at": datetime.now(timezone.utc).isoformat()
                },
                "$inc": {"pdp_attempts": 1}
            }
        )

        logger.info(
            "SUCCESS | ID: %s | Title: %s | Images: %s",
            document["source_property_id"],
            document.get("title"),
            len(document.get("images", []))
        )

        if not document.get("images"):
            logger.warning(
                "NO PROPERTY IMAGES FOUND | ID: %s | "
                "HTML saved for offline inspection: %s",
                listing_id,
                saved_html_path
            )

        return True

    except Exception as error:
        error_message = str(error)
        logger.exception(
            "FAILED | Property ID: %s | Error: %s",
            listing_id or "unknown",
            error_message
        )

        # Keep pending so the same record can be retried.
        pl_collection.update_one(
            {"_id": record_id},
            {
                "$set": {"pdp_error": error_message},
                "$inc": {"pdp_attempts": 1}
            }
        )
        return False


# ============================================================
# MAIN
# ============================================================

def main():
    logger.info("Starting Housing.com PDP scraper...")
    logger.info("Source collection: %s", SOURCE_COLLECTION)
    logger.info("Target collection: %s", TARGET_COLLECTION)
    logger.info("PageSave directory: %s", PAGESAVE_DIR)

    query = {"pdp_status": "pending"}
    total = pl_collection.count_documents(query)
    pending_records = pl_collection.find(query)

    logger.info("Pending properties found: %s", total)

    successful = 0
    failed = 0

    for index, record in enumerate(pending_records, start=1):
        logger.info("Processing %s/%s", index, total)

        if process_property(record):
            successful += 1
        else:
            failed += 1

        if index < total:
            time.sleep(REQUEST_DELAY)

    logger.info("----------------------------------")
    logger.info("PDP SCRAPING COMPLETED")
    logger.info("Total processed: %s", successful + failed)
    logger.info("Successful: %s", successful)
    logger.info("Failed: %s", failed)
    logger.info("----------------------------------")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.warning("Scraper stopped by user.")
    except Exception:
        logger.exception("Scraper stopped due to a fatal error.")
    finally:
        mongo_client.close()



# # import os
# # import re
# # import json
# # import time
# # import logging
# # import requests

# # from datetime import datetime, timezone
# # from pymongo import MongoClient, ASCENDING
# # from pymongo.errors import PyMongoError


# # # ============================================================
# # # CONFIGURATION
# # # ============================================================

# # MONGO_URI = "mongodb://localhost:27017/"
# # DATABASE_NAME = "righttorent"

# # SOURCE_COLLECTION = "pl"
# # TARGET_COLLECTION = "pdp"

# # REQUEST_TIMEOUT = 30
# # REQUEST_DELAY = 2

# # # Add your actual Smartproxy/Decodo credentials to environment
# # # variables before running this script.
# # smart_decodo = {
# #     # "https": os.getenv("DECODO_HTTPS_PROXY"),
# #     # "http": os.getenv("DECODO_HTTP_PROXY")

# #     'https': 'http://U0000132814:0ka0j_M7Bf9tdjYUpu@unblock.smartproxy.com:60000',
# #     'http': 'http://U0000132814:0ka0j_M7Bf9tdjYUpu@unblock.smartproxy.com:60000'
# # }

# # if not all(smart_decodo.values()):
# #     raise ValueError(
# #         "Smartproxy configuration missing. "
# #         "Set DECODO_HTTPS_PROXY and DECODO_HTTP_PROXY."
# #     )

# # HEADERS = {
# #     "User-Agent": (
# #         "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
# #         "AppleWebKit/537.36 (KHTML, like Gecko) "
# #         "Chrome/131.0.0.0 Safari/537.36"
# #     ),
# #     "Accept": (
# #         "text/html,application/xhtml+xml,"
# #         "application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
# #     ),
# #     "Accept-Language": "en-IN,en;q=0.9",
# #     "Connection": "keep-alive"
# # }

# # logging.basicConfig(
# #     level=logging.INFO,
# #     format="%(asctime)s | %(levelname)s | %(message)s"
# # )


# # # ============================================================
# # # MONGODB CONNECTION
# # # ============================================================

# # client = MongoClient(MONGO_URI)

# # db = client[DATABASE_NAME]

# # pl_collection = db[SOURCE_COLLECTION]
# # pdp_collection = db[TARGET_COLLECTION]

# # # Prevent duplicate PDP records.
# # pdp_collection.create_index(
# #     [("source_property_id", ASCENDING)],
# #     unique=True
# # )


# # # ============================================================
# # # HELPER FUNCTIONS
# # # ============================================================

# # def safe_int(value):
# #     try:
# #         return int(float(value))
# #     except (TypeError, ValueError):
# #         return None


# # def extract_json_state(html):

# #     pattern = (
# #         r'window\.__INITIAL_STATE__\s*=\s*'
# #         r'JSON\.parse\(("(?:\\.|[^"\\])*")\)'
# #     )

# #     match = re.search(pattern, html, re.DOTALL)

# #     if not match:
# #         raise ValueError("INITIAL_STATE not found in PDP HTML")

# #     # Decode the JavaScript string.
# #     decoded_json_string = json.loads(match.group(1))

# #     # Decode the actual JSON state.
# #     return json.loads(decoded_json_string)


# # def get_feature_map(data):

# #     result = {}

# #     def walk(obj):

# #         if isinstance(obj, dict):

# #             label = obj.get("label") or obj.get("name")
# #             value = obj.get("value")

# #             if label and value is not None:
# #                 result[str(label).strip().lower()] = value

# #             for value_item in obj.values():
# #                 walk(value_item)

# #         elif isinstance(obj, list):

# #             for item in obj:
# #                 walk(item)

# #     walk(data)

# #     return result


# # def extract_images(obj):

# #     images = []
# #     seen = set()

# #     def walk(item):

# #         if isinstance(item, dict):

# #             src = item.get("src") or item.get("url")

# #             if isinstance(src, str) and src.startswith("http"):
# #                 if src not in seen:
# #                     seen.add(src)
# #                     images.append(src)

# #             for value in item.values():
# #                 walk(value)

# #         elif isinstance(item, list):

# #             for value in item:
# #                 walk(value)

# #     walk(obj)

# #     return images


# # def extract_amenities(items):

# #     if not isinstance(items, list):
# #         return []

# #     return [
# #         item.get("label")
# #         for item in items
# #         if isinstance(item, dict) and item.get("label")
# #     ]


# # def get_floor_number(value):

# #     if value is None:
# #         return None

# #     match = re.search(r"\d+", str(value))

# #     return int(match.group()) if match else None


# # # ============================================================
# # # PDP DATA EXTRACTION
# # # ============================================================

# # def parse_property(state, source_record):

# #     property_state = state.get("propertyDetails", {})
# #     details = property_state.get("details", {})

# #     if not details:
# #         raise ValueError("Property details missing from PDP state")

# #     listing_id = str(details.get("listingId") or "")

# #     if not listing_id:
# #         raise ValueError("Listing ID missing")

# #     address_data = details.get("address") or {}
# #     coords = details.get("coords") or []

# #     feature_config = get_feature_map(
# #         details.get("featureAndConfig", {})
# #     )

# #     display_price = details.get("displayPrice") or {}

# #     property_details = details.get("details") or {}

# #     images = extract_images(
# #         property_details.get("images", [])
# #     )

# #     flat_amenities = extract_amenities(
# #         details.get("flatAmenities", [])
# #     )

# #     society_amenities = extract_amenities(
# #         details.get("societyAmenities", [])
# #     )

# #     sellers = details.get("sellers") or []

# #     seller_name = None

# #     if sellers and isinstance(sellers[0], dict):
# #         seller_name = sellers[0].get("name")

# #     latitude = None
# #     longitude = None

# #     try:
# #         latitude = float(coords[0])
# #         longitude = float(coords[1])
# #     except (IndexError, TypeError, ValueError):
# #         pass

# #     built_up = details.get("builtUpArea") or {}

# #     carpet_area = feature_config.get("carpet area")
# #     floor_value = feature_config.get("floor number")
# #     age_value = feature_config.get("age of property")

# #     description_data = details.get("description") or {}

# #     description = description_data.get(
# #         "overviewDescription"
# #     )

# #     property_record = {

# #         # Identification
# #         "source": "housing.com",
# #         "source_url": source_record["source_url"],
# #         "source_property_id": listing_id,

# #         # Basic property information
# #         "title": details.get("title"),
# #         "property_type": details.get("propertyType"),
# #         "rent": safe_int(details.get("price")),
# #         "description": description,

# #         # Financial details
# #         "deposit": display_price.get("displayDeposit"),
# #         "maintenance": display_price.get("displayMaintenance"),
# #         "brokerage": display_price.get("displayBrokerage"),

# #         # Property specifications
# #         "bedrooms": safe_int(
# #             (details.get("propertyInformation") or {}).get("bedrooms")
# #         ),
# #         "bathrooms": safe_int(
# #             (details.get("propertyInformation") or {}).get("bathrooms")
# #         ),
# #         "balconies": safe_int(
# #             feature_config.get("balcony")
# #         ),

# #         "built_up_area_sqft": safe_int(
# #             built_up.get("value")
# #         ),

# #         "carpet_area_sqft": safe_int(carpet_area),

# #         "furnishing": feature_config.get("furnishing"),

# #         "floor": get_floor_number(floor_value),

# #         "total_floors": (
# #             get_floor_number(floor_value.split("of")[-1])
# #             if isinstance(floor_value, str) and "of" in floor_value.lower()
# #             else None
# #         ),

# #         "property_age": age_value,

# #         "project_name": feature_config.get("project name"),

# #         "lease_type": feature_config.get("lease type"),

# #         "parking": feature_config.get("parking"),

# #         "parking_info": feature_config.get("parking info"),

# #         "price_negotiable": feature_config.get("price negotiable"),

# #         # Location
# #         "address": address_data.get("address"),
# #         "latitude": latitude,
# #         "longitude": longitude,

# #         "locality": (
# #             (property_state.get("meta") or {})
# #             .get("polygon", {})
# #             .get("name")
# #         ),

# #         "city": (
# #             (property_state.get("meta") or {})
# #             .get("selectedCity", {})
# #             .get("name")
# #         ),

# #         # Amenities
# #         "flat_amenities": flat_amenities,
# #         "society_amenities": society_amenities,

# #         # Images
# #         "images": images,

# #         # Seller
# #         "seller": seller_name,

# #         # Availability and source status
# #         "source_status": details.get("status"),
# #         "available_from": (
# #             (details.get("npCleanupFeatures") or {}).get("availableFrom")
# #         ),

# #         # Metadata
# #         "scraped_at_utc": datetime.now(timezone.utc),
# #         "verified": False,
# #         "demo": False
# #     }

# #     # Validate essential data before saving.
# #     if not property_record["title"]:
# #         raise ValueError("Property title missing")

# #     if property_record["rent"] is None:
# #         raise ValueError("Property rent missing")

# #     return property_record


# # # ============================================================
# # # PROCESS ONE PDP
# # # ============================================================

# # def process_property(record):

# #     source_id = record["_id"]
# #     url = record.get("source_url")

# #     if not url:
# #         logging.error("Missing source_url | Mongo ID: %s", source_id)
# #         return

# #     logging.info("Processing: %s", url)

# #     try:

# #         # Request PDP through Smartproxy.
# #         response = requests.get(
# #             url,
# #             headers=HEADERS,
# #             timeout=REQUEST_TIMEOUT,
# #             proxies=smart_decodo
# #         )

# #         logging.info(
# #             "HTTP Status: %s | %s",
# #             response.status_code,
# #             url
# #         )

# #         # Only process HTTP 200.
# #         if response.status_code != 200:
# #             raise ValueError(
# #                 f"HTTP request failed: {response.status_code}"
# #             )

# #         # Extract embedded state.
# #         state = extract_json_state(response.text)

# #         # Parse required property details.
# #         property_data = parse_property(state, record)

# #         # Save/update PDP record.
# #         pdp_collection.update_one(
# #             {"source_property_id": property_data["source_property_id"]},
# #             {"$set": property_data},
# #             upsert=True
# #         )

# #         # Mark source record done only after successful save.
# #         pl_collection.update_one(
# #             {"_id": source_id},
# #             {
# #                 "$set": {
# #                     "pdp_status": "done",
# #                     "pdp_error": None,
# #                     "pdp_last_scraped_at": datetime.now(timezone.utc)
# #                 },
# #                 "$inc": {
# #                     "pdp_attempts": 1
# #                 }
# #             }
# #         )

# #         logging.info(
# #             "SUCCESS | Listing ID: %s",
# #             property_data["source_property_id"]
# #         )

# #     except Exception as error:

# #         logging.exception("FAILED | %s", url)

# #         pl_collection.update_one(
# #             {"_id": source_id},
# #             {
# #                 "$set": {
# #                     "pdp_error": str(error),
# #                     "pdp_last_attempt_at": datetime.now(timezone.utc)
# #                 },
# #                 "$inc": {
# #                     "pdp_attempts": 1
# #                 }
# #             }
# #         )


# # # ============================================================
# # # MAIN SCRAPER
# # # ============================================================

# # def main():

# #     logging.info("Housing.com PDP Scraper Started")

# #     pending_records = pl_collection.find({
# #         "pdp_status": "pending"
# #     }).sort("_id", ASCENDING)

# #     total = pl_collection.count_documents({
# #         "pdp_status": "pending"
# #     })

# #     logging.info("Pending PDP URLs: %s", total)

# #     processed = 0

# #     for record in pending_records:

# #         process_property(record)

# #         processed += 1

# #         logging.info(
# #             "Progress: %s/%s",
# #             processed,
# #             total
# #         )

# #         time.sleep(REQUEST_DELAY)

# #     logging.info("PDP Scraping Completed")

# #     logging.info(
# #         "Done: %s | Pending: %s",
# #         pl_collection.count_documents({"pdp_status": "done"}),
# #         pl_collection.count_documents({"pdp_status": "pending"})
# #     )


# # if __name__ == "__main__":

# #     try:
# #         main()

# #     finally:
# #         client.close()


# import json
# import re
# import time
# import logging
# from pathlib import Path
# from datetime import datetime, timezone
# from urllib.parse import urlparse
# from typing import Any

# import requests
# from pymongo import MongoClient, ASCENDING
# from pymongo.errors import PyMongoError


# # ============================================================
# # CONFIGURATION
# # ============================================================

# MONGO_URI = "mongodb://localhost:27017/"
# DATABASE_NAME = "righttorent"

# SOURCE_COLLECTION = "pl"
# TARGET_COLLECTION = "pdp"

# SCRAPE_DO_URL = "https://api.scrape.do/"

# TOKEN_FILE = Path(
#     r"C:\Users\ADMIN\OneDrive\Desktop\kunj_scrapedo.txt"
# )

# REQUEST_TIMEOUT = 90
# REQUEST_DELAY = 3

# # ============================================================
# # LOGGING
# # ============================================================

# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s | %(levelname)s | %(message)s"
# )

# logger = logging.getLogger(__name__)


# # ============================================================
# # DATABASE
# # ============================================================

# mongo_client = MongoClient(MONGO_URI)

# db = mongo_client[DATABASE_NAME]

# pl_collection = db[SOURCE_COLLECTION]
# pdp_collection = db[TARGET_COLLECTION]

# pdp_collection.create_index(
#     [("source_property_id", ASCENDING)],
#     unique=True
# )


# # ============================================================
# # SCRAPE.DO
# # ============================================================

# def load_scrape_token():

#     if not TOKEN_FILE.exists():
#         raise FileNotFoundError(
#             f"Scrape.do token file not found: {TOKEN_FILE}"
#         )

#     token = TOKEN_FILE.read_text(encoding="utf-8").strip()

#     if not token:
#         raise ValueError("Scrape.do token file is empty.")

#     return token


# SCRAPE_DO_TOKEN = load_scrape_token()


# def fetch_pdp_html(url: str) -> str:

#     response = requests.get(
#         SCRAPE_DO_URL,
#         params={
#             "token": SCRAPE_DO_TOKEN,
#             "url": url
#         },
#         timeout=REQUEST_TIMEOUT
#     )

#     if response.status_code != 200:
#         raise RuntimeError(
#             f"Scrape.do returned HTTP {response.status_code}"
#         )

#     if not response.text:
#         raise RuntimeError("Scrape.do returned an empty response.")

#     return response.text


# # ============================================================
# # INITIAL STATE EXTRACTION
# # ============================================================

# def extract_initial_state(html: str) -> dict:

#     pattern = (
#         r'window\.__INITIAL_STATE__\s*=\s*'
#         r'JSON\.parse\(("(?:\\.|[^"\\])*")\)'
#     )

#     match = re.search(pattern, html, re.DOTALL)

#     if not match:
#         raise ValueError(
#             "window.__INITIAL_STATE__ was not found in PDP HTML."
#         )

#     decoded_string = json.loads(match.group(1))
#     state = json.loads(decoded_string)

#     if not isinstance(state, dict):
#         raise ValueError("Invalid INITIAL_STATE structure.")

#     return state


# # ============================================================
# # HELPERS
# # ============================================================

# def safe_get(data: Any, *keys, default=None):

#     current = data

#     for key in keys:

#         if isinstance(current, dict):
#             current = current.get(key)

#         elif isinstance(current, list) and isinstance(key, int):
#             current = current[key] if len(current) > key else None

#         else:
#             return default

#         if current is None:
#             return default

#     return current


# def extract_feature_map(features):

#     result = {}

#     if isinstance(features, dict):

#         for key, value in features.items():

#             if isinstance(value, dict):
#                 label = (
#                     value.get("label")
#                     or value.get("name")
#                     or key
#                 )

#                 result[label] = (
#                     value.get("value")
#                     or value.get("displayValue")
#                 )

#             else:
#                 result[key] = value

#     elif isinstance(features, list):

#         for item in features:

#             if not isinstance(item, dict):
#                 continue

#             label = (
#                 item.get("label")
#                 or item.get("name")
#                 or item.get("title")
#             )

#             value = (
#                 item.get("value")
#                 or item.get("displayValue")
#                 or item.get("description")
#             )

#             if label:
#                 result[label] = value

#     return result


# def extract_amenities(items):

#     result = []

#     if not isinstance(items, list):
#         return result

#     for item in items:

#         if not isinstance(item, dict):
#             continue

#         result.append({
#             "label": item.get("label"),
#             "count": item.get("count"),
#             "icon": item.get("icon")
#         })

#     return result


# def extract_images(*sources):

#     images = []
#     seen = set()

#     def scan(value):

#         if isinstance(value, dict):

#             src = value.get("src")

#             if isinstance(src, str) and src.startswith("http"):

#                 if src not in seen:

#                     seen.add(src)

#                     images.append({
#                         "src": src,
#                         "alt": value.get("alt"),
#                         "caption": value.get("caption"),
#                         "tag": value.get("tag")
#                     })

#             for child in value.values():
#                 scan(child)

#         elif isinstance(value, list):

#             for child in value:
#                 scan(child)

#     for source in sources:
#         scan(source)

#     return images


# def extract_listing_id(url: str, details: dict):

#     listing_id = details.get("listingId")

#     if listing_id:
#         return str(listing_id)

#     match = re.search(r"/rent/(\d+)", url)

#     if match:
#         return match.group(1)

#     return None


# def parse_amount(value):

#     if value is None:
#         return None

#     if isinstance(value, (int, float)):
#         return value

#     digits = re.sub(r"[^\d.]", "", str(value))

#     if not digits:
#         return None

#     try:
#         return float(digits) if "." in digits else int(digits)
#     except ValueError:
#         return None


# # ============================================================
# # PROPERTY PARSER
# # ============================================================

# def parse_property(state: dict, source_record: dict):

#     property_details = state.get("propertyDetails", {})
#     details = property_details.get("details", {})

#     if not details:
#         raise ValueError(
#             "propertyDetails.details is missing from INITIAL_STATE."
#         )

#     source_url = source_record.get("source_url")

#     if not source_url:
#         raise ValueError("Source record has no source_url.")

#     listing_id = extract_listing_id(source_url, details)

#     if not listing_id:
#         raise ValueError("Could not determine property listing ID.")

#     address_data = details.get("address") or {}
#     built_up_area = details.get("builtUpArea") or {}
#     display_price = details.get("displayPrice") or {}

#     sellers = details.get("sellers") or []
#     seller_name = (
#         sellers[0].get("name")
#         if sellers and isinstance(sellers[0], dict)
#         else None
#     )

#     feature_map = extract_feature_map(
#         details.get("featureAndConfig")
#     )

#     # Additional feature information
#     additional_features = extract_feature_map(
#         details.get("features")
#     )

#     cleanup_features = extract_feature_map(
#         details.get("npCleanupFeatures")
#     )

#     # Amenities
#     flat_amenities = extract_amenities(
#         details.get("flatAmenities")
#     )

#     society_amenities = extract_amenities(
#         details.get("societyAmenities")
#     )

#     # Property images
#     linked_details = safe_get(
#         state,
#         "details",
#         "details",
#         default={}
#     )

#     images = extract_images(
#         linked_details,
#         details.get("images"),
#         details.get("imageGallery")
#     )

#     # Location
#     coordinates = details.get("coords") or []

#     latitude = None
#     longitude = None

#     if len(coordinates) >= 2:

#         try:
#             latitude = float(coordinates[0])
#             longitude = float(coordinates[1])
#         except (TypeError, ValueError):
#             pass

#     meta = state.get("meta") or {}

#     # Property document
#     document = {

#         "source_property_id": listing_id,

#         "source_url": source_url,
#         "source_platform": "Housing.com",

#         # Basic property information
#         "title": details.get("title"),
#         "description": safe_get(
#             details,
#             "description",
#             "overviewDescription"
#         ),

#         "property_type": (
#             source_record.get("property_type")
#             or details.get("propertyType")
#         ),

#         "rent": parse_amount(details.get("price")),
#         "currency": source_record.get("currency", "INR"),

#         "bhk": (
#             safe_get(details, "propertyInformation", "bedrooms")
#             or source_record.get("bhk")
#         ),

#         "area": {
#             "value": built_up_area.get("value"),
#             "unit": built_up_area.get("unit")
#         },

#         "address": address_data.get("address"),

#         "locality": (
#             safe_get(meta, "polygon", "name")
#             or source_record.get("locality")
#         ),

#         "city": (
#             safe_get(meta, "selectedCity", "name")
#             or source_record.get("city")
#         ),

#         "latitude": latitude,
#         "longitude": longitude,

#         # Pricing information
#         "pricing": {
#             "rent": parse_amount(details.get("price")),
#             "deposit": parse_amount(
#                 display_price.get("displayDeposit")
#             ),
#             "maintenance": parse_amount(
#                 display_price.get("displayMaintenance")
#             ),
#             "brokerage": parse_amount(
#                 display_price.get("displayBrokerage")
#             ),
#             "display_deposit": display_price.get("displayDeposit"),
#             "display_maintenance": display_price.get(
#                 "displayMaintenance"
#             ),
#             "display_brokerage": display_price.get(
#                 "displayBrokerage"
#             )
#         },

#         # Property specifications
#         "specifications": {
#             "bedrooms": safe_get(
#                 details,
#                 "propertyInformation",
#                 "bedrooms"
#             ),
#             "bathrooms": safe_get(
#                 details,
#                 "propertyInformation",
#                 "bathrooms"
#             ),
#             "parking": safe_get(
#                 details,
#                 "propertyInformation",
#                 "parking"
#             ),
#             "features": feature_map,
#             "additional_features": additional_features,
#             "cleanup_features": cleanup_features
#         },

#         # Amenities
#         "flat_amenities": flat_amenities,
#         "society_amenities": society_amenities,

#         # Images
#         "images": images,

#         # Seller
#         "seller": {
#             "name": seller_name
#         },

#         # Listing information
#         "listing_status": details.get("status"),
#         "is_active": details.get("isActiveProperty"),

#         "highlights": details.get("highlights") or [],

#         "available_from": (
#             cleanup_features.get("Available From")
#             or cleanup_features.get("availableFrom")
#         ),

#         "property_updated_at": details.get("updatedAt"),

#         # Preserve source listing information
#         "source_listing": {
#             "title": source_record.get("title"),
#             "property_type": source_record.get("property_type"),
#             "rent": source_record.get("rent"),
#             "bhk": source_record.get("bhk"),
#             "area_sqft": source_record.get("area_sqft"),
#             "address": source_record.get("address"),
#             "locality": source_record.get("locality"),
#             "city": source_record.get("city")
#         },

#         # Scraping metadata
#         "verified": False,
#         "demo": False,

#         "scraped_at_utc": datetime.now(
#             timezone.utc
#         ).isoformat()
#     }

#     return document


# # ============================================================
# # PROCESS ONE PROPERTY
# # ============================================================

# def process_property(record):

#     record_id = record["_id"]
#     source_url = record.get("source_url")

#     try:

#         if not source_url:
#             raise ValueError("Missing source_url.")

#         logger.info(
#             "Fetching property: %s",
#             source_url
#         )

#         # Fetch HTML through Scrape.do
#         html = fetch_pdp_html(source_url)

#         # Decode Housing.com initial state
#         state = extract_initial_state(html)

#         # Parse property details
#         document = parse_property(state, record)

#         # Save PDP first
#         pdp_collection.update_one(
#             {
#                 "source_property_id":
#                     document["source_property_id"]
#             },
#             {
#                 "$set": document
#             },
#             upsert=True
#         )

#         # Only mark PL record done after successful PDP save
#         pl_collection.update_one(
#             {"_id": record_id},
#             {
#                 "$set": {
#                     "pdp_status": "done",
#                     "pdp_error": None,
#                     "pdp_completed_at": datetime.now(
#                         timezone.utc
#                     ).isoformat()
#                 },
#                 "$inc": {
#                     "pdp_attempts": 1
#                 }
#             }
#         )

#         logger.info(
#             "SUCCESS | Listing ID: %s | Title: %s",
#             document["source_property_id"],
#             document.get("title")
#         )

#         return True

#     except Exception as error:

#         error_message = str(error)

#         logger.error(
#             "FAILED | %s | %s",
#             source_url,
#             error_message
#         )

#         # Keep status pending so it can be retried
#         pl_collection.update_one(
#             {"_id": record_id},
#             {
#                 "$set": {
#                     "pdp_error": error_message
#                 },
#                 "$inc": {
#                     "pdp_attempts": 1
#                 }
#             }
#         )

#         return False


# # ============================================================
# # MAIN
# # ============================================================

# def main():

#     logger.info("Starting Housing.com PDP scraper...")
#     logger.info("Source collection: %s", SOURCE_COLLECTION)
#     logger.info("Target collection: %s", TARGET_COLLECTION)

#     pending_records = pl_collection.find({
#         "pdp_status": "pending"
#     })

#     total = pl_collection.count_documents({
#         "pdp_status": "pending"
#     })

#     logger.info("Pending properties found: %s", total)

#     successful = 0
#     failed = 0

#     for index, record in enumerate(pending_records, start=1):

#         logger.info(
#             "Processing %s/%s",
#             index,
#             total
#         )

#         if process_property(record):
#             successful += 1
#         else:
#             failed += 1

#         if index < total:
#             time.sleep(REQUEST_DELAY)

#     logger.info("----------------------------------")
#     logger.info("PDP SCRAPING COMPLETED")
#     logger.info("Total processed: %s", successful + failed)
#     logger.info("Successful: %s", successful)
#     logger.info("Failed: %s", failed)
#     logger.info("----------------------------------")


# if __name__ == "__main__":

#     try:
#         main()

#     except KeyboardInterrupt:
#         logger.warning("Scraper stopped by user.")

#     except Exception:
#         logger.exception("Scraper stopped due to a fatal error.")

#     finally:
#         mongo_client.close()