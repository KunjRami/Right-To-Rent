from fastapi import APIRouter, Depends, HTTPException
import re
from datetime import datetime, timezone
from uuid import uuid4
from app.schemas.models import EnquiryIn
from app.database.mongodb import properties, enquiries, pdp, pl
from app.api.deps import current_user, owner_user

router = APIRouter(prefix="/enquiries", tags=["Enquiries"])

@router.post("")
async def send_enquiry(body: EnquiryIn, user=Depends(current_user)):
    prop = await pdp.find_one({"source_property_id": body.propertyId})
    if not prop:
        prop = await pl.find_one({"$or": [
            {"source_property_id": body.propertyId},
            {"source_url": {"$regex": f"/rent/{re.escape(body.propertyId)}(?:-|$)"}}
        ]})
    if not prop:
        prop = await properties.find_one({"_id": body.propertyId, "verificationStatus": "approved"})
    if not prop:
        raise HTTPException(404, "Property not found")
    seller = prop.get("seller") or {}
    seller_name = seller.get("name", "") if isinstance(seller, dict) else str(seller or "")
    record = {
        "_id": str(uuid4()), "propertyId": body.propertyId,
        "ownerId": prop.get("ownerId"), "sellerName": seller_name,
        "propertyTitle": prop.get("title") or (prop.get("source_listing") or {}).get("title", ""),
        "tenantId": user["id"], "tenantName": user["name"],
        "message": body.message, "status": "new",
        "createdAt": datetime.now(timezone.utc)
    }
    await enquiries.insert_one(record)
    return {"id": record["_id"], "status": "submitted"}

@router.get("/owner")
async def owner_enquiries(user=Depends(owner_user)):
    rows = await enquiries.find({"ownerId": user["id"]}).sort("createdAt", -1).to_list(length=500)
    for row in rows:
        row["id"] = row.pop("_id")
    return rows
