from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings

client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
db = client[settings.database_name]
users = db.users
properties = db.properties
pl = db.pl
pdp = db.pdp
favorites = db.favorites
enquiries = db.enquiries
reports = db.reports
