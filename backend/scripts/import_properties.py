import os
import re
import argparse
from datetime import datetime, timezone
from html import unescape

from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError


# =====================================================
# CONFIGURATION
# =====================================================

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017"
)

DATABASE_NAME = "righttorent"

SOURCE_COLLECTION = "pdp"
TARGET_COLLECTION = "properties"

SOURCE_PLATFORM = "Housing.com"


# =====================================================
# GENERAL HELPERS
# =====================================================

def clean_html(value):

    if not value:
        return ""

    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"</p>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)

    value = unescape(value)

    return re.sub(r"\s+", " ", value).strip()


def safe_int(value, default=0):

    try:

        if value is None:
            return default

        return int(float(value))

    except (ValueError, TypeError):
        return default


def get_nested(data, *keys, default=None):

    current = data

    for key in keys:

        if not isinstance(current, dict):
            return default

        current = current.get(key)

        if current is None:
            return default

    return current


def parse_number(value):

    if value is None:
        return 0

    match = re.search(r"\d+", str(value))

    return int(match.group()) if match else 0


# =====================================================
# AREA EXTRACTION
# =====================================================

def extract_area(pdp):

    features = get_nested(
        pdp,
        "specifications",
        "features",
        default={}
    )

    # Prefer carpet area over built-up area.

    carpet_area = features.get("Carpet area")

    if carpet_area:

        result = parse_number(carpet_area)

        if result:
            return result

    area = pdp.get("area", {})

    if isinstance(area, dict):

        return safe_int(area.get("value"))

    return 0


# =====================================================
# FLOOR INFORMATION
# =====================================================

def extract_floor(pdp):

    features = get_nested(
        pdp,
        "specifications",
        "features",
        default={}
    )

    floor_text = (
        features.get("Floor number")
        or get_nested(
            pdp,
            "specifications",
            "cleanup_features",
            default={}
        ).get("Floor Number")
        or ""
    )

    match = re.search(
        r"(\d+)\s*(?:of|/)\s*(\d+)",
        str(floor_text),
        re.I
    )

    if match:

        return (
            int(match.group(1)),
            int(match.group(2))
        )

    floor = parse_number(floor_text)

    return floor, 0


# =====================================================
# AVAILABILITY DATE
# =====================================================

def extract_available_date(pdp):

    value = pdp.get("available_from", "")

    if not value:
        return ""

    match = re.search(
        r"(\d{1,2}/\d{1,2}/\d{4})",
        str(value)
    )

    if match:

        try:

            date = datetime.strptime(
                match.group(1),
                "%d/%m/%Y"
            )

            return date.strftime("%Y-%m-%d")

        except ValueError:
            pass

    return str(value)


# =====================================================
# AMENITIES
# =====================================================

def extract_amenities(pdp):

    amenities = set()

    for field in [
        "flat_amenities",
        "society_amenities"
    ]:

        for item in pdp.get(field, []):

            if isinstance(item, dict):

                label = item.get("label")

                if label:
                    amenities.add(label.strip())

    for item in pdp.get("highlights", []):

        if isinstance(item, str):
            amenities.add(item.strip())

    amenities.discard("")

    return sorted(amenities)


# =====================================================
# IMAGE EXTRACTION
# =====================================================

def extract_images(pdp):

    images = []
    seen = set()

    excluded_assets = [
        "locateonmap",
        "gptweconomic"
    ]

    for image in pdp.get("images", []):

        if isinstance(image, str):

            src = image
            image_data = {}

        elif isinstance(image, dict):

            src = image.get("src", "")
            image_data = image

        else:
            continue

        if not src:
            continue

        if not src.startswith("https://"):
            continue

        if "housingcdn.com" not in src:
            continue

        if any(
            asset in src.lower()
            for asset in excluded_assets
        ):
            continue

        if src in seen:
            continue

        seen.add(src)

        images.append({

            "src": src,

            "alt": image_data.get("alt"),

            "caption": image_data.get("caption"),

            "tag": image_data.get("tag", "property")

        })

    return images


# =====================================================
# PARKING
# =====================================================

def extract_parking(pdp):

    features = get_nested(
        pdp,
        "specifications",
        "features",
        default={}
    )

    parking = features.get("Parking")

    if parking:

        return str(parking).lower() not in [
            "no",
            "not available",
            "none"
        ]

    parking_count = get_nested(
        pdp,
        "specifications",
        "parking",
        default=0
    )

    return safe_int(parking_count) > 0


# =====================================================
# CITY AND STATE
# =====================================================

def extract_city(pdp):

    address = pdp.get("address", "")

    parts = [
        part.strip()
        for part in address.split(",")
        if part.strip()
    ]

    if parts:

        last_part = parts[-1]

        known_cities = [
            "Ahmedabad",
            "Vadodara",
            "Baroda",
            "Surat",
            "Rajkot",
            "Gandhinagar",
            "Anand",
            "Mehsana",
            "Bhavnagar",
            "Jamnagar",
            "Nadiad",
            "Bharuch",
            "Vapi",
            "Navsari"
        ]

        for city in known_cities:

            if last_part.lower() == city.lower():
                return city

        return last_part

    return ""


def extract_state(pdp):

    city = extract_city(pdp).lower()

    gujarat_cities = [
        "ahmedabad",
        "vadodara",
        "baroda",
        "surat",
        "rajkot",
        "gandhinagar",
        "anand",
        "mehsana",
        "bhavnagar",
        "jamnagar",
        "nadiad",
        "bharuch",
        "vapi",
        "navsari"
    ]

    if city in gujarat_cities:
        return "Gujarat"

    return ""


# =====================================================
# PROPERTY TRANSFORMATION
# =====================================================

def transform_property(pdp):

    specifications = pdp.get("specifications", {})

    features = specifications.get("features", {})

    pricing = pdp.get("pricing", {})

    source_listing = pdp.get("source_listing", {})

    floor, total_floors = extract_floor(pdp)

    bedrooms = safe_int(
        specifications.get("bedrooms")
        or pdp.get("bhk")
    )

    bathrooms = safe_int(
        specifications.get("bathrooms")
    )

    balconies = safe_int(
        features.get("Balcony")
    )

    rent = safe_int(
        pricing.get("rent")
        or pdp.get("rent")
    )

    deposit = safe_int(
        pricing.get("deposit")
    )

    maintenance = safe_int(
        pricing.get("maintenance")
    )

    furnishing = (
        features.get("Furnishing")
        or "Not Specified"
    )

    city = extract_city(pdp)

    latitude = pdp.get("latitude")

    longitude = pdp.get("longitude")

    seller = pdp.get("seller", {})

    title = (
        source_listing.get("title")
        or pdp.get("title")
        or f"{bedrooms} BHK {pdp.get('property_type', 'Property')}"
    )

    locality = (
        pdp.get("locality")
        or ""
    )

    address = pdp.get("address", "")

    # Remove source's promotional HTML.

    description = clean_html(
        pdp.get("description", "")
    )

    property_document = {

        "owner_id": None,

        "title": title,

        "description": description,

        "property_type": (
            pdp.get("property_type")
            or source_listing.get("property_type")
            or "Other"
        ),

        "rent": rent,

        "deposit": deposit,

        "maintenance": maintenance,

        "bedrooms": bedrooms,

        "bathrooms": bathrooms,

        "balconies": balconies,

        "area_sqft": extract_area(pdp),

        "furnishing": furnishing,

        "floor": floor,

        "total_floors": total_floors,

        "parking": extract_parking(pdp),

        "pets_allowed": False,

        "amenities": extract_amenities(pdp),

        "tenant_preferences": [],

        "address": address,

        "locality": locality,

        "city": city,

        "state": extract_state(pdp),

        "pincode": "",

        "latitude": latitude,

        "longitude": longitude,

        "images": extract_images(pdp),

        "available_from": extract_available_date(pdp),

        "status": (
            "available"
            if pdp.get("is_active") is True
            and pdp.get("listing_status") == "ACTIVE"
            else "inactive"
        ),

        "verified": bool(
            pdp.get("verified", False)
        ),

        "owner_name": seller.get("name", ""),

        "owner_email": "",

        "owner_phone": "",

        # Source tracking

        "source_platform": SOURCE_PLATFORM,

        "source_property_id": str(
            pdp.get("source_property_id", "")
        ),

        "source_url": pdp.get("source_url", ""),

        "scraped_at_utc": pdp.get("scraped_at_utc"),

        "updated_at": datetime.now(timezone.utc)

    }

    return property_document


# =====================================================
# VALIDATION
# =====================================================

def validate_property(pdp, prop):

    errors = []

    if not prop["source_property_id"]:
        errors.append("Missing source_property_id")

    if prop["rent"] <= 0:
        errors.append("Invalid rent")

    if prop["bedrooms"] <= 0:
        errors.append("Invalid bedroom count")

    if not prop["city"]:
        errors.append("Missing city")

    if not prop["images"]:
        errors.append("No valid property images")

    if not isinstance(pdp.get("latitude"), (int, float)):
        errors.append("Missing latitude")

    if not isinstance(pdp.get("longitude"), (int, float)):
        errors.append("Missing longitude")

    return errors


# =====================================================
# DATABASE IMPORT
# =====================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually import records into MongoDB"
    )

    args = parser.parse_args()

    client = MongoClient(MONGO_URI)

    db = client[DATABASE_NAME]

    pdp_collection = db[SOURCE_COLLECTION]

    properties_collection = db[TARGET_COLLECTION]

    print("\n======================================")
    print(" RIGHTTORENT PDP IMPORT")
    print("======================================")

    print("Database:", DATABASE_NAME)

    print("Source:", SOURCE_COLLECTION)

    print("Target:", TARGET_COLLECTION)

    print("Mode:", "LIVE IMPORT" if args.apply else "DRY RUN")

    records = pdp_collection.find({
        "demo": {"$ne": True}
    })

    operations = []

    skipped = 0

    invalid = 0

    total = 0

    for pdp in records:

        total += 1

        prop = transform_property(pdp)

        errors = validate_property(pdp, prop)

        if errors:

            invalid += 1

            print(
                f"\nSKIPPED: {prop['source_property_id']}"
            )

            print("Reasons:", ", ".join(errors))

            continue

        source_id = prop["source_property_id"]

        # Match only Housing.com imports.
        # Manually created owner properties remain untouched.

        existing = properties_collection.find_one({

            "source_platform": SOURCE_PLATFORM,

            "source_property_id": source_id

        }, {"_id": 1})

        if existing:

            print("UPDATE:", source_id)

        else:

            print("NEW:", source_id)

        # Upsert updates imported records or inserts new ones.

        operations.append(

            UpdateOne(

                {
                    "source_platform": SOURCE_PLATFORM,
                    "source_property_id": source_id
                },

                {
                    "$set": prop,

                    "$setOnInsert": {
                        "created_at": datetime.now(timezone.utc)
                    }

                },

                upsert=True

            )

        )

    print("\n======================================")
    print(" IMPORT SUMMARY")
    print("======================================")

    print("Total PDP records:", total)

    print("Valid records:", len(operations))

    print("Invalid records:", invalid)

    if not args.apply:

        print("\nDRY RUN COMPLETE.")

        print("No MongoDB records were modified.")

        print("Run with --apply to perform import.")

        client.close()

        return

    if operations:

        try:

            result = properties_collection.bulk_write(
                operations,
                ordered=False
            )

            print("\nIMPORT COMPLETED")

            print("Inserted:", result.upserted_count)

            print("Updated:", result.modified_count)

        except BulkWriteError as error:

            print("\nBULK IMPORT ERROR:")

            print(error.details)

    else:

        print("\nNo valid records available for import.")

    print("\n======================================")

    print("FINAL PROPERTY COUNT:",
          properties_collection.count_documents({}))

    print("======================================")

    client.close()


if __name__ == "__main__":
    main()