# Future Data Needed — Recommended Acquisitions

> **Nothing on this list has been acquired.** Every item is planned. The readiness
> percentages at the foot of this file are planning estimates, not measurements.

## Priority 1 — Acquire Within 1 Month

### 1. NMC Nashik Ward-Level Data (via RTI)
- **Data needed:** Ward-wise vector surveillance indices, breeding site records, fogging logs
- **Action:** Submit RTI request using the drafts in `knowledge/Government/README.md`
  (§4.1 + §4.2). **Not yet submitted.**
- **Expected response time:** 30 days under RTI Act, 2005
- **Impact on RAG:** Increases Nashik-specific coverage from 40% → 75%

### 2. data.gov.in Disease Datasets
- **Data needed:** District-wise malaria, dengue, chikungunya case data (CSV)
- **Action:** Search and download from https://data.gov.in
- **License:** GODL-India (free for any use)
- **Impact on RAG:** Fills epidemiological time-series gaps

### 3. GBIF Culicidae India Occurrences
- **Data needed:** Mosquito species distribution records across India
- **Action:** Register at gbif.org, download occurrence data (see instructions)
- **Size:** ~50,000+ records
- **Impact on RAG:** Enables species distribution queries

### 4. EpiClim Climate-Health Dataset
- **Data needed:** Weekly district-level disease + climate data (2009-2023)
- **Action:** Download from Zenodo (DOI: 10.5281/zenodo.10892042)
- **Impact on RAG:** Enables climate-disease correlation responses

---

## Priority 2 — Acquire Within 1-3 Months

### 5. IMD Station-Level Nashik Weather Data
- **Data needed:** Daily temperature, rainfall, humidity from Nashik station
- **Action:** Request from IMD Pune (formal letter or paid access)
- **Alternative:** NASA POWER API data (already scripted)

### 6. Maharashtra DHS Annual VBD Reports
- **Data needed:** State-level vector control performance reports
- **Action:** Download from arogya.maharashtra.gov.in or request from DHS
- **Impact:** Fills Maharashtra operational context

### 7. Nashik Ward Boundary GIS
- **Data needed:** Digital ward boundaries for spatial queries
- **Action:** Request from NMC Town Planning / GIS cell — draft at
  `knowledge/Government/README.md` §4.3 (**not submitted**). Digitizing from PDF maps is
  the fallback, only after §5 licensing is answered in writing.
- **Tools needed:** QGIS/GDAL — **not currently installed**; `requirements.txt` declares no
  GIS dependency
- **Status:** NOT ACQUIRED (`DS-060`, `LICENSE STATUS: UNKNOWN`). Blocks any ward-boundary
  work. OSM/GADM/DataMeet geometry is **not** an acceptable substitute for official NMC
  ward boundaries.
- **Note:** joining ward polygons to `data/structured/hotspots.db` would attach real
  geometry to synthetic/demo values — see item 1 above for the real prerequisite.

### 8. ICMR-NIV Pune Publications
- **Data needed:** Dengue serotype data, arbovirus surveillance reports
- **Action:** Search PubMed for open-access IJMR articles from NIV authors
- **Impact:** Maharashtra-specific virology data

### 9. Marathi IEC Materials
- **Data needed:** Public health awareness content in Marathi
- **Action:** Contact NHM Maharashtra IEC unit, download from NHM website
- **Impact:** Enables Marathi-language chatbot responses

---

## Priority 3 — Acquire Within 3-6 Months

### 10. Malaria Atlas Project India Rasters
- **Data needed:** PfPR prevalence, incidence, ITN/IRS coverage rasters
- **Action:** Download from malariaatlas.org, clip to Maharashtra/Nashik
- **Impact:** Spatial malaria risk visualization

### 11. IR Mapper Insecticide Resistance Data
- **Data needed:** Bioassay results for Indian mosquito populations
- **Action:** Export from irmapper.com (India filter)
- **Impact:** Insecticide resistance guidance

### 12. VectorBase Species Biology
- **Data needed:** Mosquito species genomic and ecological data
- **Action:** Access via vectorbase.org
- **Impact:** Detailed species biology knowledge

### 13. OSM Nashik Water Bodies Layer
- **Data needed:** Water bodies, drains, nullahs mapped in Nashik
- **Action:** Extract from Geofabrik Maharashtra download, clip to Nashik
- **Impact:** Potential breeding site mapping

---

## Estimated Impact on RAG Readiness

| Acquisition Phase | Current | After Phase | Improvement |
|-------------------|---------|-------------|-------------|
| Current state | 78% | — | — |
| After Priority 1 | — | 86% | +8% |
| After Priority 2 | — | 92% | +6% |
| After Priority 3 | — | 96% | +4% |
