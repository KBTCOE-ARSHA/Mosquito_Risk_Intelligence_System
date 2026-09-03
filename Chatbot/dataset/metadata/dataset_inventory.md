# Dataset Inventory

This file provides a summarized list of the 88 curated resources, categorized by domain.

> **This is a curation list, not a holdings list.** Provenance audit (2026-08-18): only
> **44 of 88** rows have a data file on disk. The rest are **planned, not acquired** — they
> carry `recommended = planned` in `dataset_inventory.csv` with quality scores withheld.
> Acquired-and-present today: the WHO/SEARO PDFs under `dataset/knowledge/WHO*` and
> `dataset/structured/weather/nashik_weather_daily.csv`. Everything marked NOT ACQUIRED
> below is a target, not a resource in hand.

## Knowledge (WHO & NCVBDC)
Includes core manuals and guidelines.
- **DS-001 - DS-012**: WHO Guidelines (Global Vector Control, Malaria, Dengue, Entomological Surveillance, etc.)
- **DS-013 - DS-023**: NCVBDC Manuals (Malaria Framework, Dengue Guidelines, Field Worker Training)

## Knowledge (ICMR, CDC, Government, Manuals)
- **DS-024 - DS-027**: ICMR resources (NIMR, NIV Pune, Vector Atlas)
- **DS-028 - DS-032**: CDC resources (Aedes surveillance, bottle bioassay)
- **DS-033 - DS-037**: Government resources (NHM Maharashtra, IDSP/IHIP, NMC Nashik data)
- **DS-038 - DS-039**: FAO/WHO pesticide guidelines

## Structured Data
- **DS-040 - DS-043**: Surveillance (data.gov.in, NCVBDC monthly) — **not acquired**;
  `dataset/structured/surveillance/` holds instructions only. The demo values in
  `data/structured/hotspots.db` come from `src/seed_db.py`, not from these sources.
- **DS-044 - DS-046**: Species distributions (GBIF, IR Mapper, VectorBase)
- **DS-047 - DS-049**: Disease metrics (MAP Malaria Atlas, Harvard Dataverse)
- **DS-050 - DS-053**: Weather datasets (NASA POWER Nashik, IMD gridded)

## GIS Data — NONE ACQUIRED
- **DS-054 - DS-060**: Spatial data (GADM, Bhuvan, Survey of India, NMC ward boundaries)
  — **all planned, none acquired.** `dataset/gis/` holds download instructions only; no
  shapefile, GeoJSON, or raster exists. `DS-060` (NMC ward boundaries):
  `LICENSE STATUS: UNKNOWN`.

## Research
- **DS-061 - DS-088**: 28 research papers covering epidemiological and entomological topics.
