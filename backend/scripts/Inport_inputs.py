import json
from pymongo import MongoClient, UpdateOne
from datetime import datetime, timezone

# MongoDB Configuration
MONGO_URI = "mongodb://localhost:27017/"
DATABASE_NAME = "righttorent"

# Input JSON
JSON_FILE = r"C:\Users\ADMIN\Downloads\RightToRent-fullstack\RightToRent\backend\scripts\properties.json"

# Connect MongoDB
client = MongoClient(MONGO_URI)
db = client[DATABASE_NAME]

# Collections
pl_collection = db["pl"]

def import_properties():

    with open(JSON_FILE, "r", encoding="utf-8") as file:
        properties = json.load(file)

    operations = []

    for property_data in properties:

        source_url = property_data.get("source_url")

        if not source_url:
            print("Skipping record: source_url missing")
            continue

        property_data["pdp_status"] = "pending"
        property_data["pdp_error"] = None
        property_data["pdp_attempts"] = 0

        operations.append(
            UpdateOne(
                {"source_url": source_url},
                {
                    "$setOnInsert": {
                        **property_data,
                        "created_at": datetime.now(timezone.utc)
                    }
                },
                upsert=True
            )
        )

    if operations:
        result = pl_collection.bulk_write(operations)

        print("\nImport completed!")
        print(f"New records inserted: {result.upserted_count}")
        print(f"Existing records matched: {result.matched_count}")

    print(f"Total JSON records: {len(properties)}")

if __name__ == "__main__":
    import_properties()