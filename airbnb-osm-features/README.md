# OSM surroundings features for Copenhagen Airbnb listings

Computes, for **every** listing in Inside Airbnb's `listings_detailed.csv`, how many
food & drink places and attractions are within 500 m, and how far the nearest
attraction, rail station and metro station are. Uses OpenStreetMap, no API key needed.

## Folder Structure

```text
├── data/
│   ├── raw/
│   │   └── Input datasets and cached OSM data
│   └── processed/
│       └── Generated geographical features
│
├── src/
│   └── build_map_features.py
│       └── OSM feature extraction pipeline
│
├── requirements.txt
│   └── Python dependencies
│
└── README.md
    └── Folder documentation
```

## Run
```bash
pip install -r requirements.txt
# put Inside Airbnb's detailed file here:
#   data/raw/listings_detailed.csv
python src/build_map_features.py            # downloads POIs on first run, then uses cache
```
Output: `data/processed/listing_map_features.csv`. Join it to the rest of the listing data on `id`.

## Output columns
| Column | Meaning |
|---|---|
| `n_food_drink_500m` | restaurants, cafes, bars and pubs within 500 m |
| `n_attraction_500m` | attractions, museums, galleries, zoo/aquarium/theme parks within 500 m |
| `dist_nearest_attraction_m` | straight-line metres to the nearest attraction |
| `dist_nearest_station_m` | straight-line metres to the nearest rail station (metro, S-tog, regional, intercity) |
| `dist_nearest_metro_station_m` | straight-line metres to the nearest metro station only |

Distances are computed in EPSG:25832 (metres). The radius is the single constant `RADIUS_M` in the script.

## Reproducibility
- OSM POIs are downloaded once and **cached in `data/raw/osm_pois.gpkg`**, with
  `osm_pois_meta.json` (retrieval timestamp, tags, versions). **Commit both files.**
  This allows the same OSM data to be reused without re-downloading,
  supporting reproducibility when the same listing dataset and
  software versions are used.
- Re-download only on purpose: `python src/build_map_features.py --refresh`.
- Optional: set `OSM_SNAPSHOT_DATE` in the script to pin OSM to a date.
- Inside Airbnb scrape date used: 25 September, 2026

## Methodological notes
- Airbnb listing coordinates are approximate and may be displaced
  by up to 150 m for privacy reasons. Although a 500 m radius
  reduces sensitivity to this uncertainty, POI counts and distance
  measurements should still be interpreted cautiously.
- Food & drink is an amenity-density measure (general urban activity), not a direct tourism measure.
- OSM completeness varies, especially for small cafes and minor attractions. A POI mapped as both a node and a building could rarely be double counted.
- Bus stops are deliberately excluded due to their widespread
  coverage in Copenhagen and the lack of service frequency
  information in OSM. Public transport accessibility is therefore
  measured using rail and metro stations only.
- Metro stations are identified via OSM `station=subway` / `subway=yes`; the script stops if none are found and warns if fewer than 20 are found.

## Data sources and credits
- Listings: Inside Airbnb (https://insideairbnb.com/get-the-data/), Copenhagen, snapshot date above. Not included in this repo; download `listings_detailed.csv` and place it in `data/raw/`.
- Map data © OpenStreetMap contributors (https://www.openstreetmap.org/copyright).
