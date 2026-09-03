# GIS Data and Boundaries

> ## ACQUISITION STATUS: NOTHING ACQUIRED
>
> **This directory contains no GIS data.** It holds acquisition instructions only
> (verified by provenance audit, 2026-08-18). There is no shapefile, GeoJSON,
> raster, GeoPackage, or georeferencing sidecar file here or anywhere in the repo.
>
> Inventory rows `DS-054`-`DS-060` (`dataset/metadata/dataset_inventory.csv`) are
> **planned** sources, not acquired ones. `DS-060` (NMC ward boundaries) in particular
> is **not acquired**: `LICENSE STATUS: UNKNOWN`.
>
> **The sources listed below are NOT substitutes for the official NMC ward map.**
> GADM, DataMeet, OSM, and old ward boundaries must never stand in for the
> authoritative NMC 2025-26 ward raster when digitizing ward geometry.
>
> No GIS tooling is installed locally either - no GDAL, QGIS, rasterio, geopandas,
> shapely, fiona, or pyproj - and `requirements.txt` declares no GIS dependency.
>
> The sections below are retained as **planning information** for future acquisition.
>
> **Acquisition dossier: `dataset/knowledge/Government/README.md`** — required datasets and
> metadata, the NMC request drafts (not submitted), licensing questions, boundary-compatibility
> checks, and the acceptance criteria for marking `DS-060` acquired.
>
> Official source located and re-verified 2026-08-18 (**not downloaded, not assessed**):
> NMC publishes the **final 2025-26 prabhag structure — 31 प्रभाग, PDF only** — at
> https://nmc.gov.in/home/getfrontpage/246/246/M (page last updated 04-01-2026): अधिसूचना,
> राजपत्र, a consolidated map, 31 individual prabhag maps, and a सूचनापत्र. The previous 2022
> structure (44 प्रभाग) remains at https://nmc.gov.in/home/getfrontpage/187.
>
> **No vector/GIS boundary data is published.** Whether NMC holds the underlying vector layer
> is unknown and is the first question of the §4.3 request. Resolution, scale, and coordinate
> grid of the published PDFs are unassessed — none has been opened.
>
> **31 published prabhags is not a match with `hotspots.db`'s 31 `ward_id`s.** The demo names
> came from a hardcoded list in `src/seed_db.py` and have never been compared with NMC's
> official prabhag names. Equal counts are a coincidence, not a join key.

## Demo GIS (synthetic) — prototype only, NOT an acquisition

A schematic demo map ships with the prototype so the product can be shown before authoritative
NMC geometry exists. It changes none of the status above.

| Artefact | Purpose |
|---|---|
| `scripts/gen_demo_wards.py` | Deterministic generator (`seed 42`), validates and fails loudly |
| `static/demo_wards.geojson` | 31 schematic tiles, one per demo `ward_id` |
| `static/map.html` | Dependency-free inline-SVG viewer (no Leaflet, no tiles, no CDN) |

What this demo geometry is, stated plainly:

- **Synthetic.** Invented layout tiles produced by a seeded generator, reproducible from source.
- **Not NMC-derived.** Not traced, digitized, or approximated from any NMC map, and not derived
  from OSM, GADM, DataMeet, or any third-party boundary dataset.
- **Not authoritative,** and carries no geographic accuracy: coordinates are abstract layout units
  in a 0-100 box, not WGS84 and not any real CRS. The viewer draws them in its own SVG viewBox, so
  no basemap and no real-world positioning is involved anywhere.
- **Does NOT satisfy `DS-060`.** That row stays `recommended = planned`, NOT ACQUIRED,
  `LICENSE STATUS: UNKNOWN`.
- **Does NOT unblock Phase 5.5.** Every blocker in `knowledge/Government/README.md` §7 still
  stands: no authoritative geometry, no licensing answer, no GIS toolchain, no authoritative
  surveillance data.
- **Exists only for prototype demonstration** of the end-to-end product.

`ward_id` 1-31 matches `data/structured/hotspots.db` (itself synthetic/demo data from
`src/seed_db.py`) purely so the demo can join. NMC's final 2025-26 structure also has 31 प्रभाग,
but **that coincidence has not been verified as a correspondence** and must not be presented as one.

**Controlled migration path.** If authoritative NMC ward geometry is acquired and its licensing
answered in writing (`knowledge/Government/README.md` §5, §6): acquire and record the file under
`dataset/gis/` with its full metadata block, satisfy the §6 acceptance criteria, then replace
`static/demo_wards.geojson` with geometry derived from it, update the map's provenance labelling to
match what the data then actually is, and retire `scripts/gen_demo_wards.py`. **The label follows
the data — never the reverse.**

---

This directory stores spatial boundary files and GIS data.

## Planned GIS Layers & Sources (none acquired)
1. **GADM**: Global Administrative Areas (https://gadm.org/) for state and district boundaries.
2. **DataMeet**: Open spatial data community (https://github.com/datameet/maps).
3. **OSM**: OpenStreetMap data.

## Downloading OSM Nashik Extract
1. Go to Geofabrik: https://download.geofabrik.de/asia/india.html
2. Download the `india-latest.osm.pbf` or sub-region if available.
3. Use QGIS or osmium to clip the data for Nashik district bounding box.

## Accessing Bhuvan Portal
1. Visit Bhuvan ISRO portal: https://bhuvan.nrsc.gov.in/
2. Explore "Open Data Archive" to download satellite imagery and thematic datasets.

## Accessing MahaSDI
1. Visit Maharashtra Spatial Data Infrastructure (MahaSDI).
2. Register/Login to access state-level administrative boundaries.

## Clipping Maharashtra/Nashik subsets
- Use QGIS or `geopandas` in Python. Load the India-level boundary.
- Filter by attribute (e.g., `STATE = 'Maharashtra'` or `DISTRICT = 'Nashik'`).
- Export selected features to a new GeoJSON.

## NMC Ward Boundary Digitization Guidance (planned procedure - not performed)
No ward has been digitized. The official NMC ward map has not been obtained, so no
georeferencing, control points, or geometry exist. If official shapefiles are unavailable:
1. Obtain Ward maps from Nashik Municipal Corporation (NMC).
2. Georeference the image in QGIS against a base map (OSM/Google Satellite).
3. Create a new polygon layer and trace the ward boundaries.
4. Add attribute fields for Ward Number and Name.
5. Record every ground control point (pixel location, real-world coordinate, landmark,
   coordinate source) and report the transformation type, GCP count, per-GCP residual,
   and RMS error. Do not convert pixel error to metres without a defensible basis.
6. Preserve `Source: Nashik Municipal Corporation`. Do not redistribute the source map.
   Until derivative-geometry rights are confirmed in writing, record
   `LICENSE STATUS: UNKNOWN`.
