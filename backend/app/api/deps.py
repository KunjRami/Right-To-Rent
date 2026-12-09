from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.security import decode_token
from app.database.mongodb import users

bearer = HTTPBearer(auto_error=False)

async def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, "Sign in to continue")
    payload = decode_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        raise HTTPException(401, "Invalid or expired session")
    user = await users.find_one({"_id": payload["sub"]}, {"passwordHash": 0})
    if not user:
        raise HTTPException(401, "Account not found")
    user["id"] = user.pop("_id")
    return user

async def owner_user(user=Depends(current_user)):
    if user.get("role") not in ("owner", "admin"):
        raise HTTPException(403, "Owner account required")
    return user

async def admin_user(user=Depends(current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Administrator access required")
    return user
