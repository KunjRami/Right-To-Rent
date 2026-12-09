# import requests
# from pathlib import Path
# import re
# import json


# TOKEN_FILE = Path(
#     r"C:\Users\ADMIN\OneDrive\Desktop\scraper_proxy\scrapdo.txt"
# )

# token = TOKEN_FILE.read_text(encoding="utf-8").strip()

# target_url = "https://housing.com/"

# scrape_url = "https://api.scrape.do/"

# params = {
#     "token": token,
#     "url": target_url
# }

# try:
#     response = requests.get(
#         scrape_url,
#         params=params,
#         timeout=60
#     )

#     print("HTTP Status:", response.status_code)
#     print("Response Length:", len(response.text))
#     print("Response Preview:", response.text[:500])

# except requests.exceptions.RequestException as error:
#     print("Request failed:", error)


# html = response.text

# pattern = (
#     r'window\.__INITIAL_STATE__\s*=\s*'
#     r'JSON\.parse\(("(?:\\.|[^"\\])*")\)'
# )

# match = re.search(pattern, html, re.DOTALL)

# if match:
#     print("\nSUCCESS: INITIAL_STATE found!")

#     decoded = json.loads(match.group(1))
#     state = json.loads(decoded)

#     details = state.get(
#         "propertyDetails", {}
#     ).get("details", {})

#     print("Listing ID:", details.get("listingId"))
#     print("Title:", details.get("title"))
#     print("Rent:", details.get("price"))

# else:
#     print("\nINITIAL_STATE not found in response.")

import requests
import re
import json
from pathlib import Path

TOKEN_FILE = Path(
    r"C:\Users\ADMIN\OneDrive\Desktop\scraper_proxy\scrapdo.txt"
)

token = TOKEN_FILE.read_text(encoding="utf-8").strip()

PDP_URL = (
    "https://housing.com/rent/"
    "21589535-1800-sqft-3-bhk-apartment-on-rent-in-vastrapur-ahmedabad"
)

response = requests.get(
    "https://api.scrape.do/",
    params={
        "token": token,
        "url": PDP_URL
    },
    timeout=90
)

print("HTTP Status:", response.status_code)

if response.status_code != 200:
    print("Request failed:", response.text[:500])
    raise SystemExit

html = response.text

pattern = (
    r'window\.__INITIAL_STATE__\s*=\s*'
    r'JSON\.parse\(("(?:\\.|[^"\\])*")\)'
)

match = re.search(pattern, html, re.DOTALL)

if not match:
    print("INITIAL_STATE not found.")
    raise SystemExit

decoded = json.loads(match.group(1))
state = json.loads(decoded)

print("\nTop-level state keys:", list(state.keys()))

property_details = state.get("propertyDetails", {})
details = property_details.get("details", {})

if not details:
    print("\nProperty details not found.")
    print("Property details keys:", list(property_details.keys()))
    raise SystemExit

print("\nSUCCESS: Property PDP data found!")
print("Listing ID:", details.get("listingId"))
print("Title:", details.get("title"))
print("Rent:", details.get("price"))
print("Area:", details.get("builtUpArea"))
print("Address:", details.get("address", {}).get("address"))
print("Seller:", (details.get("sellers") or [{}])[0].get("name"))