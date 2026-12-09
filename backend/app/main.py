from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.mongodb import client, properties, pdp, pl
from app.api import auth, properties as properties_api, favorites, enquiries, admin
from app.services.seed import seed_database


app = FastAPI(
    title="RightToRent API",
    version="1.0.0",
    description="Location-aware rental discovery backend"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_origin,
        "https://righttorent-frontend.onrender.com",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Register API routes
app.include_router(auth.router, prefix="/api")
app.include_router(properties_api.router, prefix="/api")
app.include_router(favorites.router, prefix="/api")
app.include_router(enquiries.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


# Create indexes only when they do not already exist
async def ensure_index(collection, field):
    indexes = await collection.index_information()

    for index in indexes.values():
        if index.get("key") == [(field, 1)]:
            return

    await collection.create_index(field, unique=False)


@app.on_event("startup")
async def startup():
    # Verify MongoDB connection
    await client.admin.command("ping")

    # Owner-created property indexes
    await properties.create_index([("location", "2dsphere")])

    await properties.create_index([
        ("verificationStatus", 1),
        ("availabilityStatus", 1)
    ])

    # Scraped property indexes
    # Preserve existing indexes, including unique indexes.
    await ensure_index(pdp, "source_property_id")
    await ensure_index(pl, "source_property_id")

    # Seed admin and owner accounts
    await seed_database()


@app.on_event("shutdown")
async def shutdown():
    client.close()


@app.get("/api/health")
async def health():
    try:
        await client.admin.command("ping")

        return {
            "status": "ok",
            "database": "connected",
            "name": "RightToRent"
        }

    except Exception as e:
        return {
            "status": "error",
            "database": "disconnected",
            "detail": str(e)
        }


@app.get("/")
async def root():
    return {
        "message": "RightToRent API is running",
        "docs": "/docs"
    }
