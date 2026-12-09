from datetime import datetime, timezone
from app.database.mongodb import users
from app.core.security import hash_password


async def seed_database():
    # Rental inventory is read from pl/pdp or genuine owner submissions.
    # Do not generate fictional sample property records.
    if not await users.find_one({"email": "admin@righttorent.com"}):
        await users.insert_one({
            "_id": "seed-admin", "name": "RightToRent Admin",
            "email": "admin@righttorent.com", "phone": "", "role": "admin",
            "passwordHash": hash_password("Admin@12345"), "isVerified": True,
            "createdAt": datetime.now(timezone.utc)
        })
    if not await users.find_one({"email": "demo.owner@righttorent.com"}):
        await users.insert_one({
            "_id": "seed-owner", "name": "Demo Owner",
            "email": "demo.owner@righttorent.com", "phone": "", "role": "owner",
            "passwordHash": hash_password("Owner@12345"), "isVerified": True,
            "createdAt": datetime.now(timezone.utc)
        })
