from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import admin_user
from app.database.mongodb import users, properties, enquiries, pdp, pl

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.get("/stats")
async def stats(user=Depends(admin_user)):
    pdp_ids = await pdp.distinct("source_property_id")
    scraped_count = await pdp.count_documents({"is_active": {"$ne": False}}) + await pl.count_documents({"source_property_id": {"$nin": pdp_ids}})
    owner_count = await properties.count_documents({"isDemo": {"$ne": True}})
    return {"users": await users.count_documents({}), "properties": scraped_count + owner_count,
      "pendingListings": await properties.count_documents({"verificationStatus": "pending", "isDemo": {"$ne": True}}),
      "approvedListings": scraped_count + await properties.count_documents({"verificationStatus": "approved", "isDemo": {"$ne": True}}),
      "enquiries": await enquiries.count_documents({})}

@router.get("/pending-properties")
async def pending(user=Depends(admin_user)):
    docs = await properties.find({"verificationStatus": "pending"}).to_list(length=500)
    for doc in docs:
        doc["id"] = doc.pop("_id")
    return docs

@router.patch("/properties/{property_id}/approve")
async def approve(property_id: str, user=Depends(admin_user)):
    res = await properties.update_one({"_id": property_id}, {"$set": {"verificationStatus": "approved"}})
    if not res.matched_count: raise HTTPException(404, "Listing not found")
    return {"ok": True, "status": "approved"}

@router.patch("/properties/{property_id}/reject")
async def reject(property_id: str, user=Depends(admin_user)):
    res = await properties.update_one({"_id": property_id}, {"$set": {"verificationStatus": "rejected"}})
    if not res.matched_count: raise HTTPException(404, "Listing not found")
    return {"ok": True, "status": "rejected"}
