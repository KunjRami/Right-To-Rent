from fastapi import APIRouter, Depends
import re
from app.database.mongodb import favorites, properties, pdp, pl
from app.api.deps import current_user
from app.api.properties import serialize

router = APIRouter(prefix="/favorites", tags=["Favorites"])

@router.get("")
async def list_favorites(user=Depends(current_user)):
    ids = [x["propertyId"] for x in await favorites.find({"userId": user["id"]}).to_list(length=500)]
    items = []
    for property_id in ids:
        doc = await pdp.find_one({"source_property_id": property_id})
        if not doc:
            doc = await pl.find_one({"$or": [
                {"source_property_id": property_id},
                {"source_url": {"$regex": f"/rent/{re.escape(property_id)}(?:-|$)"}}
            ]})
        if not doc:
            doc = await properties.find_one({"_id": property_id, "verificationStatus": "approved"})
        if doc:
            items.append(serialize(doc))
    return {"ids": ids, "items": items}

@router.post("/{property_id}")
async def toggle_favorite(property_id: str, user=Depends(current_user)):
    existing = await favorites.find_one({"userId": user["id"], "propertyId": property_id})
    if existing:
        await favorites.delete_one({"_id": existing["_id"]})
        return {"favorited": False}
    await favorites.insert_one({"userId": user["id"], "propertyId": property_id})
    return {"favorited": True}
