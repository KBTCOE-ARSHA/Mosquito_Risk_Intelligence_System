# 📥 Master Download Guide — Mosquito RAG Nashik Dataset

> **Why manual?** WHO IRIS, NCVBDC, and several other government sites block automated downloads (curl/wget). All PDFs must be downloaded via browser.

---

## 🔴 Priority 1 — Core Knowledge Documents (Download First)

### WHO Publications → Save to `knowledge/WHO/`

| # | Document | Download URL |
|---|----------|-------------|
| 1 | Global Vector Control Response 2017-2030 | https://iris.who.int/bitstream/handle/10665/259205/9789241512978-eng.pdf |
| 2 | Malaria Vector Control Guidelines 2019 | https://iris.who.int/bitstream/handle/10665/310862/9789241550499-eng.pdf |
| 3 | Dengue Guidelines 2009 | https://iris.who.int/bitstream/handle/10665/44188/9789241547871_eng.pdf |
| 4 | Entomological Surveillance Manual 2022 | https://iris.who.int/bitstream/handle/10665/352812/9789240051102-eng.pdf |
| 5 | Larval Source Management 2013 | https://iris.who.int/bitstream/handle/10665/85379/9789241505604_eng.pdf |
| 6 | IVM Handbook 2012 | https://iris.who.int/bitstream/handle/10665/44768/9789241502801_eng.pdf |
| 7 | Insecticide Resistance Test Procedures 2016 | https://iris.who.int/bitstream/handle/10665/250677/9789241511575-eng.pdf |
| 8 | SEARO Aedes Surveillance SOPs 2019 | https://apps.who.int/iris/handle/10665/329767 |
| 9 | Aedes Insecticide Resistance Monitoring 2016 | https://iris.who.int/handle/10665/204588 |
| 10 | Pictorial ID Key Disease Vectors 2020 | https://iris.who.int/handle/10665/332193 |
| 11 | Dengue Guidelines 2024 Update | https://iris.who.int/handle/10665/375735 |
| 12 | NTD Global Report 2024 | https://iris.who.int/handle/10665/376338 |

> **Tip:** On WHO IRIS, click "Download" or the PDF icon. If the direct link gives an error, search the title on https://iris.who.int/

### NCVBDC Publications → Save to `knowledge/NCVBDC/`

| # | Document | Source |
|---|----------|--------|
| 1 | National Framework for Malaria Elimination 2016-2030 | https://ncvbdc.mohfw.gov.in/ → Malaria → Guidelines |
| 2 | National Strategic Plan for Malaria Elimination | https://ncvbdc.mohfw.gov.in/ → Malaria → Strategic Plan |
| 3 | Dengue/DHF Clinical Management Guidelines | https://ncvbdc.mohfw.gov.in/ → Dengue → Guidelines |
| 4 | Chikungunya Guidelines | https://ncvbdc.mohfw.gov.in/ → Chikungunya → Guidelines |
| 5 | Japanese Encephalitis Guidelines | https://ncvbdc.mohfw.gov.in/ → JE → Guidelines |
| 6 | Filariasis Elimination Guidelines | https://ncvbdc.mohfw.gov.in/ → Filariasis → Guidelines |
| 7 | Zika Virus Contingency Plan | https://ncvbdc.mohfw.gov.in/ → Zika → Guidelines |
| 8 | IVM Operational Guidelines | https://ncvbdc.mohfw.gov.in/ → IVM |
| 9 | Field Worker Training Manual | https://ncvbdc.mohfw.gov.in/ → Training Materials |
| 10 | Entomological Surveillance Guidelines | https://ncvbdc.mohfw.gov.in/ → Entomology |
| 11 | Malaria Diagnosis & Treatment Guidelines | https://ncvbdc.mohfw.gov.in/ → Malaria → Treatment |

> **Tip:** Navigate https://ncvbdc.mohfw.gov.in/ sidebar → disease name → look for "Guidelines" or "IEC Materials" sections.

### CDC Publications → Save to `knowledge/CDC/`

| # | Document | URL |
|---|----------|-----|
| 1 | Aedes Surveillance & Control Guide | https://www.cdc.gov/mosquitoes/guidelines/surveillance-and-control.html |
| 2 | CDC Bottle Bioassay Protocol | https://www.cdc.gov/mosquitoes/php/laboratories/bottle-bioassay.html |
| 3 | Yellow Book - Mosquito-Borne Diseases | https://wwwnc.cdc.gov/travel/yellowbook/2024/infections-diseases/mosquito-borne-diseases |

> Save as PDF from browser (Ctrl+P → Save as PDF) for HTML pages.

---

## 🟠 Priority 2 — Structured Datasets

### EpiClim Dataset → Save to `structured/surveillance/`
- **URL:** https://zenodo.org/records/10892042
- **Action:** Click "Download" on the Zenodo page
- **Expected:** CSV file, ~8,985 records, CC BY 4.0

### data.gov.in → Save to `structured/surveillance/`
- Search "malaria district wise cases" at https://data.gov.in
- Search "dengue state wise cases"
- Download CSV/XLS files

### NASA POWER Weather → Run script
```bash
cd dataset/structured/weather/
python download_nashik_weather.py
```

### GBIF Culicidae India → Save to `structured/species/`
- Follow instructions in `structured/species/GBIF_download_instructions.md`
- Requires free account at https://www.gbif.org

### Malaria Atlas Project → Save to `structured/disease/`
- Follow instructions in `structured/disease/MAP_download_instructions.md`
- Visit https://malariaatlas.org/data-directory/

### IR Mapper → Save to `structured/species/`
- Follow instructions in `structured/species/IR_Mapper_instructions.md`
- Visit https://www.irmapper.com/

---

## 🟡 Priority 3 — GIS Data

> **None of the sources in this section is a substitute for official NMC ward boundaries.**
> GADM, DataMeet, and OSM are district/administrative reference layers only. NMC ward geometry
> must come from NMC — see `knowledge/Government/README.md` (§2A) for the acquisition path and
> `gis/README.md` for current status (nothing acquired).

### NMC ward/prabhag boundaries → REQUIRED, NOT ACQUIRED (`DS-060`)
- **Not downloadable from any third party.** Request from NMC Town Planning / GIS cell.
- Official source, re-verified 2026-08-18: **final 2025-26 prabhag structure, 31 प्रभाग,
  PDF only** — https://nmc.gov.in/home/getfrontpage/246/246/M (page updated 04-01-2026).
  Previous 2022 structure (44 प्रभाग): https://nmc.gov.in/home/getfrontpage/187.
  **No vector/GIS boundary is published by NMC** — that is what must be requested.
- Acquisition procedure, required metadata, licensing questions and acceptance criteria:
  `knowledge/Government/README.md`
- `LICENSE STATUS: UNKNOWN` — do not publish derived geometry before licensing is answered.


### GADM India Boundaries → Save to `gis/`
- **URL:** https://gadm.org/download_country.html → Select "India"
- Download GeoJSON Level 2 (districts) or Level 3 (sub-districts)
- See `gis/GADM_download_instructions.md`

### DataMeet Boundaries → Save to `gis/`
- **URL:** https://github.com/datameet/maps
- Clone repo or download ZIP
- See `gis/DataMeet_download_instructions.md`

### OSM Nashik → Save to `gis/`
- **URL:** https://download.geofabrik.de/asia/india.html → Maharashtra
- See `gis/README.md` for clipping instructions

---

## 🟢 Priority 4 — Research Papers

Run the automated download script:
```bash
cd dataset/research/
python download_open_access.py
```

Or manually download papers listed in `research/PAPERS_CATALOG.md`

---

## ✅ Post-Download Checklist

- [ ] All WHO PDFs are valid (open in PDF reader, not blank)
- [ ] All NCVBDC PDFs downloaded
- [ ] EpiClim CSV loads in Python/Excel
- [ ] NASA POWER script ran successfully
- [ ] GIS: nothing acquired — a downloaded GADM/DataMeet/OSM file does **not** satisfy the
      NMC ward-boundary requirement (`DS-060`); see `knowledge/Government/README.md`
- [ ] Research papers downloaded (at least Tier 1)
- [ ] Run `python dataset/research/download_open_access.py` for open access papers
