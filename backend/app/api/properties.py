from datetime import datetime, timezone
from math import radians, sin, cos, sqrt, atan2
import re
from uuid import uuid4
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.database.mongodb import properties, pdp, pl
from app.schemas.models import PropertyIn
from app.api.deps import current_user, owner_user

router = APIRouter(prefix="/properties", tags=["Properties"])


def _number(value: Any, default: float = 0) -> float:
    try:
        if isinstance(value, dict):
            value = value.get("value", default)
        if value is None or value == "":
            return default
        if isinstance(value, str):
            cleaned = value.replace(",", "")
            match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
            return float(match.group(0)) if match else default
        return float(value)
    except (TypeError, ValueError):
        return default


def _clean_images(raw: Any) -> list[str]:
    output, seen = [], set()
    for item in raw or []:
        url = item.get("src") if isinstance(item, dict) else item
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        low = url.lower()
        if "/demand/" in low or "locateonmap" in low or low in seen:
            continue
        seen.add(low)
        output.append(url)
    return output


def _source_property_id(doc: dict) -> str:
    value = doc.get("source_property_id") or doc.get("property_id")
    if value:
        return str(value)
    source_url = doc.get("source_url") or doc.get("url") or ""
    match = re.search(r"/rent/(\d+)", str(source_url))
    if match:
        return match.group(1)
    return str(doc.get("_id", ""))


def _city_from_text(text: str) -> str:
    parts = [x.strip() for x in (text or "").split(",") if x.strip()]
    for part in reversed(parts):
        if part.lower() in {"gujarat", "india", "380059"}:
            continue
        if any(x in part.lower() for x in ("ahmedabad", "vadodara", "surat", "rajkot", "gandhinagar", "mehsana", "bhavnagar", "jamnagar", "anand", "bharuch")):
            return part
    return ""


def serialize(doc: dict | None) -> dict | None:
    if not doc:
        return None

    # Scraped Housing PDP document
    if doc.get("source_listing") or doc.get("pricing") or doc.get("specifications") or doc.get("flat_amenities") or doc.get("society_amenities"):
        source = doc.get("source_listing") or {}
        specs = doc.get("specifications") or {}
        features = {}
        features.update(specs.get("features") or {})
        features.update(specs.get("additional_features") or {})
        features.update(specs.get("cleanup_features") or {})
        pricing = doc.get("pricing") or {}
        area = doc.get("area") or {}
        area_sqft = _number(area, _number(source.get("area_sqft"), _number(features.get("Build Up") or features.get("Built-up area"))))
        images = _clean_images(doc.get("images") or ([doc.get("image")] if doc.get("image") else []))
        address = doc.get("address") or source.get("address") or ""
        locality = doc.get("locality") or source.get("locality") or ""
        city = doc.get("city") or source.get("city") or _city_from_text(address)
        lat = _number(doc.get("latitude"), _number((doc.get("location") or {}).get("coordinates", [0, 0])[1] if doc.get("location") else 0))
        lng = _number(doc.get("longitude"), _number((doc.get("location") or {}).get("coordinates", [0, 0])[0] if doc.get("location") else 0))
        flat = [x.get("label") for x in doc.get("flat_amenities", []) if isinstance(x, dict) and x.get("label")]
        society = [x.get("label") for x in doc.get("society_amenities", []) if isinstance(x, dict) and x.get("label")]
        amenities = list(dict.fromkeys(flat + society + (doc.get("highlights") or [])))
        rent = _number(pricing.get("rent"), _number(doc.get("rent"), _number(source.get("rent"))))
        deposit = _number(pricing.get("deposit"))
        maintenance = _number(pricing.get("maintenance"))
        brokerage = _number(pricing.get("brokerage"))
        seller = doc.get("seller") or {}
        seller_name = seller.get("name", "") if isinstance(seller, dict) else str(seller or "")
        title = source.get("title") or doc.get("title") or f"{doc.get('bhk', '')} BHK {doc.get('property_type', 'Property')}"
        return {
            "id": _source_property_id(doc),
            "title": title, "description": doc.get("description") or "",
            "type": doc.get("property_type") or source.get("property_type") or "Property",
            "propertyType": doc.get("property_type") or source.get("property_type") or "Property",
            "beds": int(_number(specs.get("bedrooms"), _number(doc.get("bhk")))),
            "baths": int(_number(specs.get("bathrooms"))),
            "area": area_sqft, "areaUnit": area.get("unit") or "sq.ft",
            "rent": rent, "currency": doc.get("currency") or "INR",
            "deposit": deposit, "maintenance": maintenance, "brokerage": brokerage,
            "furnishing": features.get("Furnishing") or "Not specified",
            "amenities": amenities, "flatAmenities": doc.get("flat_amenities") or [],
            "societyAmenities": doc.get("society_amenities") or [],
            "highlights": doc.get("highlights") or [],
            "images": images, "image": images[0] if images else "",
            "locality": locality, "city": city, "state": "Gujarat",
            "address": address, "addressText": ", ".join(x for x in [address, city] if x),
            "lat": lat, "lng": lng, "latitude": lat, "longitude": lng,
            "owner": seller_name or "Property contact", "seller": seller_name,
            "verified": bool(doc.get("verified", False)),
            "available": doc.get("available_from") or features.get("Available From") or "Availability not specified",
            "posted": doc.get("scraped_at_utc") or doc.get("property_updated_at") or "",
            "floor": features.get("Floor number") or features.get("Floor Number") or "",
            "carpetArea": features.get("Carpet area") or features.get("Carpet Area") or "",
            "builtUpArea": features.get("Build Up") or features.get("Built Up") or features.get("Built-up area") or "",
            "propertyAge": features.get("Age of property") or "",
            "facing": features.get("Main entrance facing") or features.get("Facing") or "",
            "parking": features.get("Parking Info") or features.get("Parking") or "",
            "balcony": features.get("Balcony") or "",
            "leaseType": features.get("Lease type") or "",
            "priceNegotiable": features.get("Price Negotiable") or "",
            "sourcePropertyId": _source_property_id(doc),
            "isScraped": True,
            "descriptionText": doc.get("description") or "",
        }

    # Listing-only scraper record from pl
    if doc.get("source_property_id") or doc.get("property_type") or doc.get("area_sqft") is not None:
        images = _clean_images(doc.get("images") or ([doc.get("image")] if doc.get("image") else []))
        address = doc.get("address") or ""
        locality = doc.get("locality") or ""
        city = doc.get("city") or _city_from_text(address)
        area_value = _number(doc.get("area_sqft"))
        if not area_value:
            area_match = re.search(r"(\d[\d,]*)-sqft", str(doc.get("source_url") or ""), re.IGNORECASE)
            if area_match:
                area_value = _number(area_match.group(1))
        return {
            "id": _source_property_id(doc),
            "title": doc.get("title") or "Rental property",
            "description": doc.get("description") or "",
            "type": doc.get("property_type") or "Property",
            "propertyType": doc.get("property_type") or "Property",
            "beds": int(_number(doc.get("bhk"))), "baths": int(_number(doc.get("bathrooms"))),
            "area": area_value, "areaUnit": "sq.ft",
            "rent": _number(doc.get("rent")), "currency": doc.get("currency") or "INR",
            "deposit": _number(doc.get("deposit")), "maintenance": 0, "brokerage": 0,
            "furnishing": doc.get("furnishing") or "Not specified",
            "amenities": doc.get("amenities") or [],
            "flatAmenities": [], "societyAmenities": [], "highlights": [],
            "images": images, "image": images[0] if images else "",
            "locality": locality, "city": city, "state": "Gujarat",
            "address": address, "addressText": ", ".join(x for x in [address, city] if x),
            "lat": _number(doc.get("latitude")), "lng": _number(doc.get("longitude")),
            "latitude": _number(doc.get("latitude")), "longitude": _number(doc.get("longitude")),
            "owner": doc.get("seller") or "Property contact", "seller": doc.get("seller") or "",
            "verified": False, "available": doc.get("availability") or "Availability not specified",
            "posted": doc.get("scraped_at_utc") or "", "isScraped": True,
            "sourcePropertyId": _source_property_id(doc),
        }

    # Native owner-created listing
    addr = doc.get("address") or {}
    coords = (doc.get("location") or {}).get("coordinates") or [0, 0]
    images = _clean_images(doc.get("images") or [])
    image = images[0] if images else ""
    native_doc = dict(doc)
    native_doc.pop("_id", None)
    return {
        **native_doc,
        "id": str(doc.get("_id", "")),
        "latitude": _number(coords[1] if len(coords) > 1 else 0),
        "longitude": _number(coords[0] if len(coords) > 0 else 0),
        "lat": _number(coords[1] if len(coords) > 1 else 0),
        "lng": _number(coords[0] if len(coords) > 0 else 0),
        "locality": addr.get("locality", ""),
        "city": addr.get("city", ""),
        "state": addr.get("state", ""),
        "type": doc.get("propertyType", "Apartment"),
        "beds": doc.get("bedrooms", 0), "baths": doc.get("bathrooms", 0),
        "area": doc.get("areaSqFt", 0), "image": image,
        "images": images, "address": ", ".join(x for x in [addr.get("locality"), addr.get("city"), addr.get("state")] if x), "addressText": ", ".join(x for x in [addr.get("locality"), addr.get("city"), addr.get("state")] if x),
        "verified": doc.get("verificationStatus") == "approved",
        "owner": doc.get("ownerName", "Property Owner"),
        "posted": doc.get("createdAt", ""),
        "available": doc.get("availableFrom", "Available now"),
        "amenities": doc.get("amenities") or [],
        "isScraped": False,
    }


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 2*r*atan2(sqrt(a), sqrt(1-a))


def _is_active_scraped(doc: dict) -> bool:
    if doc.get("is_active") is False:
        return False
    status = str(doc.get("listing_status") or "").upper()
    return status not in {"INACTIVE", "DELETED", "EXPIRED", "REMOVED"}


@router.get("")
async def search_properties(
    lat: float | None = None, lng: float | None = None, radius_km: float | None = None,
    south: float | None = None, north: float | None = None, west: float | None = None, east: float | None = None,
    max_rent: int | None = None, min_rent: int | None = None,
    min_beds: int | None = None, property_type: str | None = None,
    furnishing: str | None = None, q: str | None = None,
    sort: str = "recommended", skip: int = 0, limit: int = 200
):
    # PDP is the richest scraped source. PL supplies listings that have not yet had a PDP scrape.
    pdp_docs = await pdp.find({}).to_list(length=5000)
    seen_source_ids = set()
    results = []
    for raw in pdp_docs:
        if not _is_active_scraped(raw):
            continue
        item = serialize(raw)
        if not item or not item["rent"]:
            continue
        results.append(item)
        if item.get("sourcePropertyId"):
            seen_source_ids.add(item["sourcePropertyId"])

    pl_docs = await pl.find({}).to_list(length=5000)
    for raw in pl_docs:
        if not _is_active_scraped(raw):
            continue
        sid = _source_property_id(raw)
        if sid and sid in seen_source_ids:
            continue
        item = serialize(raw)
        if item and item["rent"]:
            results.append(item)
            if sid:
                seen_source_ids.add(sid)

    # Keep user-submitted listings, but never show seeded/demo examples.
    own_docs = await properties.find({"isDemo": {"$ne": True}}).to_list(length=2000)
    for raw in own_docs:
        if raw.get("verificationStatus") != "approved" or raw.get("availabilityStatus") != "available":
            continue
        results.append(serialize(raw))

    q_norm = (q or "").strip().lower()
    filtered = []
    for item in results:
        rent = _number(item.get("rent"))
        if min_rent is not None and rent < min_rent: continue
        if max_rent is not None and rent > max_rent: continue
        if min_beds is not None and min_beds > 0 and _number(item.get("beds")) < min_beds: continue
        if property_type and property_type != "Any" and str(item.get("type", "")).lower() != property_type.lower(): continue
        if furnishing and furnishing != "Any" and str(item.get("furnishing", "")).lower() != furnishing.lower(): continue
        if q_norm and q_norm not in " ".join(str(item.get(k, "")) for k in ("title", "address", "locality", "city", "type")).lower(): continue
        plat, plng = _number(item.get("lat")), _number(item.get("lng"))
        if south is not None and north is not None and west is not None and east is not None:
            if not (south <= plat <= north and west <= plng <= east): continue
        elif lat is not None and lng is not None and radius_km is not None:
            if not plat or not plng: continue
            if _distance_km(lat, lng, plat, plng) > radius_km: continue
        filtered.append(item)

    if sort == "price-low": filtered.sort(key=lambda x: _number(x.get("rent")))
    elif sort == "price-high": filtered.sort(key=lambda x: _number(x.get("rent")), reverse=True)
    elif sort == "newest": filtered.sort(key=lambda x: str(x.get("posted") or ""), reverse=True)
    else: filtered.sort(key=lambda x: (bool(x.get("verified")), bool(x.get("images"))), reverse=True)

    total = len(filtered)
    start = max(skip, 0)
    end = start + min(max(limit, 1), 500)
    return {"items": filtered[start:end], "count": total, "total": total}


@router.get("/mine")
async def my_properties(user=Depends(owner_user)):
    docs = await properties.find({"ownerId": user["id"]}).sort("createdAt", -1).to_list(length=300)
    return {"items": [serialize(x) for x in docs], "count": len(docs)}


@router.get("/{property_id}")
async def get_property(property_id: str):
    doc = await pdp.find_one({"source_property_id": property_id})
    if not doc:
        doc = await pl.find_one({"$or": [
            {"source_property_id": property_id},
            {"source_url": {"$regex": f"/rent/{re.escape(property_id)}(?:-|$)"}}
        ]})
    if not doc:
        try:
            doc = await properties.find_one({"_id": property_id, "verificationStatus": "approved"})
        except Exception:
            doc = None
    if not doc:
        raise HTTPException(404, "Property not found")
    return serialize(doc)


@router.post("")
async def create_property(body: PropertyIn, user=Depends(owner_user)):
    doc = body.model_dump()
    doc.update({"_id": str(uuid4()), "ownerId": user["id"], "ownerName": user["name"],
        "address": {"locality": body.locality, "city": body.city, "state": body.state},
        "location": {"type": "Point", "coordinates": [body.longitude, body.latitude]},
        "availabilityStatus": "available", "verificationStatus": "pending",
        "createdAt": datetime.now(timezone.utc), "updatedAt": datetime.now(timezone.utc)})
    await properties.insert_one(doc)
    return serialize(doc)


@router.put("/{property_id}")
async def update_property(property_id: str, body: PropertyIn, user=Depends(owner_user)):
    doc = await properties.find_one({"_id": property_id})
    if not doc: raise HTTPException(404, "Property not found")
    if doc.get("ownerId") != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "You can only edit your own listing")
    update = body.model_dump()
    update.update({"address": {"locality": body.locality, "city": body.city, "state": body.state},
      "location": {"type": "Point", "coordinates": [body.longitude, body.latitude]},
      "updatedAt": datetime.now(timezone.utc), "verificationStatus": "pending"})
    await properties.update_one({"_id": property_id}, {"$set": update})
    return serialize(await properties.find_one({"_id": property_id}))


@router.delete("/{property_id}")
async def delete_property(property_id: str, user=Depends(owner_user)):
    doc = await properties.find_one({"_id": property_id})
    if not doc: raise HTTPException(404, "Property not found")
    if doc.get("ownerId") != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "You can only remove your own listing")
    await properties.delete_one({"_id": property_id})
    return {"ok": True}
