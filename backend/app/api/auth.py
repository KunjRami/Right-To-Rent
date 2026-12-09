from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone
from uuid import uuid4
from app.schemas.models import RegisterIn, LoginIn
from app.database.mongodb import users
from app.core.security import hash_password, verify_password, create_token
from app.api.deps import current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register")
async def register(body: RegisterIn):
    email = body.email.lower()
    if await users.find_one({"email": email}):
        raise HTTPException(409, "Email already registered")
    role = body.role if body.role in ("tenant", "owner") else "tenant"
    user_id = str(uuid4())
    doc = {"_id": user_id, "name": body.name, "email": email, "phone": body.phone, "role": role,
           "passwordHash": hash_password(body.password), "createdAt": datetime.now(timezone.utc), "isVerified": False}
    await users.insert_one(doc)
    return {"accessToken": create_token(user_id, role), "user": {"id": user_id, "name": body.name, "email": email, "role": role}}

@router.post("/login")
async def login(body: LoginIn):
    user = await users.find_one({"email": body.email.lower()})
    if not user or not verify_password(body.password, user["passwordHash"]):
        raise HTTPException(401, "Email or password is incorrect")
    return {"accessToken": create_token(user["_id"], user["role"]), "user": {"id": user["_id"], "name": user["name"], "email": user["email"], "role": user["role"]}}

@router.get("/me")
async def me(user=Depends(current_user)):
    return user
