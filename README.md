# RightToRent — local full-stack application

A React + Vite map-first rental discovery app backed by FastAPI and MongoDB.

## What works in this version

- OpenStreetMap / Leaflet interactive map and rental markers
- Location lookup through OpenStreetMap Nominatim and browser geolocation
- Database-backed property search, radius search, and map-bounds search
- Rent, bedroom, type and furnishing filters
- Register / sign in (tenant or owner accounts) with JWT
- Demo accounts seeded into MongoDB
- Create rental listings as an owner (submitted pending admin approval)
- Owner-only property listing API
- Favorites persisted in MongoDB for signed-in users
- Contact-owner enquiry API and frontend enquiry action
- Admin APIs for pending listing moderation, approve/reject, and statistics
- MongoDB geospatial `2dsphere` index
- Local MongoDB via installed Windows service or included Docker Compose file

Seed properties are illustrative demo inventory; they are not real vacancies or verified offers.

## Requirements

- Windows 10/11
- Node.js 20 or newer
- Python 3.11 recommended
- MongoDB Community running locally **or** Docker Desktop

## Quick setup on Windows

### 1. Start MongoDB

**If MongoDB Community is installed as a Windows service**, open PowerShell as Administrator and run:

```powershell
net start MongoDB
```

If the service is already running, Windows may tell you that. That's fine.

**Or if you have Docker Desktop**, from this project folder:

```powershell
docker compose up -d mongodb
```

### 2. Install dependencies

Open PowerShell in the `RightToRent` folder and run:

```powershell
# Backend virtual environment
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
cd ..

# Frontend dependencies
npm install
```

If Python 3.11 isn't installed, use `py -m venv .venv` with your installed Python version (3.11/3.12 recommended), then activate it.

### 3. Start the backend

In PowerShell Terminal 1:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API health: http://127.0.0.1:8000/api/health  
Interactive API docs: http://127.0.0.1:8000/docs

### 4. Start the frontend

In PowerShell Terminal 2, from the project root:

```powershell
npm run dev
```

Open the Vite address printed in the terminal (usually http://127.0.0.1:5173).

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Property owner | `demo.owner@righttorent.local` | `Owner@12345` |
| Administrator | `admin@righttorent.local` | `Admin@12345` |

Tenant accounts can be created through the UI. Owner registrations can create property listings. Listings submitted by owners are pending review by default.

## Admin API

After signing in as admin, use the Bearer token in Swagger (`/docs`) to test:

- `GET /api/admin/stats`
- `GET /api/admin/pending-properties`
- `PATCH /api/admin/properties/{id}/approve`
- `PATCH /api/admin/properties/{id}/reject`

## Data persistence

MongoDB stores users, properties, favorites and enquiries. MongoDB's local data folder persists when using the Windows service. With Docker, the named volume `righttorent_mongo_data` persists data between container restarts.

## External services / limitations

- Nominatim is used for one-at-a-time location search; follow its public usage policy and avoid bulk/autocomplete request spam.
- OpenStreetMap map tiles are used with attribution. Public tile services are not a production hosting solution; use an appropriate provider if deployed.
- Listing photos in this build use remote demo image URLs. Image upload/storage is a next integration item.
- Demo inventory is illustrative and geographically placed for UI demonstration. Confirm property details directly; demo contacts are not real.
- JWT secret is set for local development only. Change it before deployment.
- Admin moderation is implemented as API endpoints; a dedicated admin dashboard UI is planned for the next iteration.

## Troubleshooting

- If the API says MongoDB disconnected, start the MongoDB Windows service or run `docker compose up -d mongodb`.
- If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate the venv again.
- If `npm install` fails, check network/proxy settings and retry. Node 20+ is recommended.
- If the browser cannot reach the API, make sure backend is running at `127.0.0.1:8000` and frontend is running at `127.0.0.1:5173`.
