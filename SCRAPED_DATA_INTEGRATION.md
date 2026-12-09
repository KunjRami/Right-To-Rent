# RightToRent — scraped rental data integration

## What changed

- The property API now reads detailed scraped records from MongoDB `righttorent.pdp`.
- It falls back to listing records in `righttorent.pl` when a PDP has not been scraped yet.
- Genuine owner-created records remain supported through `righttorent.properties`.
- Scraped records are normalized into one frontend response shape: rent, BHK, area, coordinates, images, seller, deposit, maintenance, brokerage, furnishing, floor, property age, facing, amenities and availability.
- The property ID is recovered from `source_property_id` or from the numeric ID in `source_url`. This matters because the included `properties.json` import records do not contain a `source_property_id` field.
- The PDP record takes precedence over its matching PL record, preventing duplicate cards.
- Inactive/deleted scraped records are filtered out.
- Existing hardcoded demo rental inventory is no longer seeded or shown.
- Favorites and enquiries resolve scraped property IDs as well as owner-created IDs.
- The property details modal now has an image gallery and a full pricing/specification section.

## MongoDB collections

| Collection | Role |
| --- | --- |
| `pl` | Imported listing-level records from `backend/scripts/properties.json` |
| `pdp` | Detailed property-page records created by `scrape_pdp.py` |
| `properties` | Listings submitted by RightToRent owners |

The included JSON currently contains listing-level fields such as rent, BHK, address, coordinates, image, seller and source URL. It is not a PDP export. The richer fields in the PDP example are expected in MongoDB's `pdp` collection.

## Run locally on Windows

1. Ensure MongoDB is running at `mongodb://localhost:27017/` (or configure `backend/.env`).
2. Run `setup-windows.bat` once to create the backend virtual environment and install dependencies.
3. Start both services with `start-local.bat`.
4. Open the Vite URL shown in the frontend terminal (normally `http://127.0.0.1:5173`).

If you need a custom MongoDB connection, copy `backend/.env.example` to `backend/.env` and update `MONGODB_URI` and other settings. The local `.env` file is intentionally not included in this package.

## Notes

- The initial map is centered on Ahmedabad because the included scraped inventory is Ahmedabad-focused.
- Search can geocode a locality/city or fall back to matching property titles and locality text.
- The frontend does not display the source platform or scraper metadata.
- Scraped seller names are shown as listing contacts. A scraped seller name alone is not a phone number or a verified owner account.
