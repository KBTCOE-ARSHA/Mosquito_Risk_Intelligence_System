# ARSHA knowledge sources

The governed RAG corpus is the set of text files in `raw/docs/`. `raw/docs/SOURCES.json` records
each file's title, authority, URL, publication date, retrieval date and licence. The ingester
(`src/enhanced_ingest.py`) copies those fields onto every chunk. Every chunk is PUBLIC,
`reference_document`, `active`/`indexed`, and readable by all roles. Rebuild the index with
`python scripts/bootstrap.py` detects corpus or manifest changes by fingerprint and rebuilds the
local index; `--reindex` remains available to force a rebuild.

Files were retrieved on 2026-09-28 and converted to text faithfully. Navigation, menus and
reference lists were removed, and long PDFs were cut to their relevant sections. Two
formatting aids were added without changing any values:
- rows of the NCVBDC state-wise tables name the table subject;
- the table headings in the NMC Environmental Status Report files spell out the report name.

## Provenance rules
- **Official third-party sources:** WHO, CDC, NCVBDC/MoHFW, ICMR-NIMR, NMC and the open-access
  PMC study are official or peer-reviewed. Figures they contain are quoted as published and
  attributed to that authority, never to ARSHA.
- **ARSHA project summaries:** files titled "ARSHA project summary/note (unofficial)" were
  written by the project. They are **not** NCVBDC, WHO or NMC documents.
- **Synthetic demo data:** ward-level Nashik values (cases, larval indices, risk levels) come
  only from the synthetic SQLite database (`src/seed_db.py`). Every structured answer carries a
  server-authored "Demo/synthetic data only" notice.
- **Licences:** each source uses the source-specific terms recorded below and in
  `raw/docs/SOURCES.json`. WHO fact-sheet excerpts are © WHO and subject to WHO's copyright,
  licensing and permissions terms; this inventory does not infer a page-specific Creative
  Commons licence from WHO's general policy for publications. CDC content is US public domain,
  NMC content must be credited to "Nashik Municipal Corporation" and used non-commercially,
  and the PMC articles are CC BY 4.0. This corpus is for non-commercial prototype use.

## Nashik data gap (summary)
As of the 2026-09-28 review, no reviewed public official source was found that publishes any of
the following for Nashik:
- ward-level dengue or malaria hotspots;
- ward-level case counts;
- ward larval indices (HI/CI/BI);
- a ward-boundary GIS file.

What is published officially:
- city-wide annual case counts in the NMC Environmental Status Reports (editions sometimes
  disagree, so always quote the edition);
- a description of NMC Malaria Department operations and citizen advice;
- the six NMC divisions;
- a July 2023 fogging plan;
- NCVBDC state-wise figures for Maharashtra.

Not included:
- NHM Maharashtra pages, which publish early-season district and municipal-corporation rankings
  but allow reproduction only with e-mailed permission;
- data.gov.in, whose API needs a key;
- two Nashik dengue studies with non-open licences;
- news reports.

Official ward-level data would need a request (or RTI) to the NMC Health (Malaria) Department.

## Files
| File | Authority | Type | Published | URL | Licence |
|---|---|---|---|---|---|
| `ARSHA_Nashik_Public_Data_Availability.txt` | ARSHA project (unofficial note) | Project note | 2026-09-28 | — | Project-authored text |
| `CDC_Culex_Mosquitoes.txt` | CDC | Guidance | Last updated September 3, 2025; last reviewed September 3, 2025 | [link](https://www.cdc.gov/mosquitoes/about/culex-mosquitoes.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Dengue_Symptoms_Testing.txt` | CDC | Guidance | Last updated August 7, 2025; last reviewed May 22, 2025 | [link](https://www.cdc.gov/dengue/signs-symptoms/index.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Insecticide_Resistance.txt` | CDC | Guidance | Last updated March 26, 2026; last reviewed March 26, 2026 | [link](https://www.cdc.gov/mosquitoes/php/insecticide-resistance/index.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Mosquito_Control_At_Home.txt` | CDC | Guidance | Last updated April 16, 2024; last reviewed April 16, 2024 | [link](https://www.cdc.gov/mosquitoes/mosquito-control/mosquito-control-at-home.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Mosquito_Life_Cycle_Aedes.txt` | CDC | Guidance | Last updated April 16, 2024; last reviewed April 16, 2024 | [link](https://www.cdc.gov/mosquitoes/about/life-cycle-of-aedes-mosquitoes.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Mosquito_Life_Cycle_Anopheles.txt` | CDC | Guidance | Last updated May 14, 2024; last reviewed May 14, 2024 | [link](https://www.cdc.gov/mosquitoes/about/life-cycle-of-anopheles-mosquitoes.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `CDC_Preventing_Mosquito_Bites.txt` | CDC | Guidance | Last updated August 28, 2024; last reviewed August 28, 2024 | [link](https://www.cdc.gov/mosquitoes/prevention/index.html) | CDC public domain (US Government work); attribution requested, no endorsement implied |
| `ICMR_NIMR_Insecticide_Resistance_Malaria_Vectors_India_2022.txt` | ICMR-NIMR | Fact sheet | Heliyon 2022 Nov 26;8(12):e11902, doi:10.1016/j.heliyon.2022.e11902 (ICMR-commissioned multicentric study, 2017-2019) | [link](https://pmc.ncbi.nlm.nih.gov/articles/PMC9732330/) | CC BY 4.0 (open access article); authors from ICMR-NIMR, ICMR, NVBDCP, ICGEB |
| `NCVBDC_Chikungunya_Facts.txt` | NCVBDC | Fact sheet | NCVBDC website footer shows 'Updated On : September 28, 2026' (site-wide); page-level date not stated | [link](https://ncvbdc.mohfw.gov.in/index1.php?lang=1&level=2&sublinkid=5968&lid=3764) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Compendium_Entomological_Surveillance_Vector_Control.txt` | NCVBDC | Guideline | not stated (NVBDCP compendium; content cites 2016 documents) | [link](https://ncvbdc.mohfw.gov.in/WriteReadData/l892s/Compendium-Entomological-Surveillance&Vector-Control-India.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Dengue_Overview.txt` | NCVBDC | Fact sheet | NCVBDC website footer shows 'Updated On : September 28, 2026' (site-wide); page-level date not stated | [link](https://ncvbdc.mohfw.gov.in/index1.php?lang=1&level=1&sublinkid=5776&lid=3690) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Insecticide_Formulations_Dosage_2022.txt` | NCVBDC | Guideline | Updated on 09.12.2022 | [link](https://ncvbdc.mohfw.gov.in/Doc/tech-specification/Insecticides-Formulations_Dosage(IRS%20and%20Larvicide).pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Malaria_Overview.txt` | NCVBDC | Fact sheet | NCVBDC website footer shows 'Updated On : September 28, 2026' (site-wide); page-level date not stated | [link](https://ncvbdc.mohfw.gov.in/index1.php?lang=1&level=1&sublinkid=5784&lid=3689) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Malaria_Treatment_Policy_MPHW_Module_2025.txt` | NCVBDC | Manual | 2025 | [link](https://ncvbdc.mohfw.gov.in/Doc/Malaria-Training-Module-MPHW-2025.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Mosquito_Control_Guidelines.txt` | ARSHA project (unofficial summary) | Project summary | 2026-08-31 | — | Project-authored text |
| `NCVBDC_National_Framework_Malaria_Elimination_2016_2030.txt` | NCVBDC | Guideline | 2016 (Framework period 2016-2030) | [link](https://ncvbdc.mohfw.gov.in/WriteReadData/l892s/National-framework-for-malaria-elimination-in-India-2016%E2%80%932030.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_NSP_Malaria_2023_27_Vector_Control.txt` | NCVBDC | Guideline | 2023 (plan period 2023-2027) | [link](https://ncvbdc.mohfw.gov.in/Doc/National-Strategic-Plan-Malaria-2023-27.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Statewise_Chikungunya_Cases.txt` | NCVBDC | Statistics | 2026 figures provisional till 30th April 2026 (as stated in table) | [link](https://ncvbdc.mohfw.gov.in/WriteReadData/l892s/63661226801781154716.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Statewise_Dengue_Cases.txt` | NCVBDC | Statistics | 2026 figures provisional till 30th April 2026 (as stated in table) | [link](https://ncvbdc.mohfw.gov.in/Doc/Dengue-Cases-deaths-2021-2026-till-April.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Statewise_Malaria_Situation.txt` | NCVBDC | Statistics | 2026 column 'Upto July' (as stated in table); exact release date not stated | [link](https://ncvbdc.mohfw.gov.in/WriteReadData/l892s/44132297901787558433.pdf) | Government of India public information (NCVBDC, MoHFW) |
| `NCVBDC_Surveillance_and_Outbreak_SOP.txt` | ARSHA project (unofficial summary) | Project summary | 2026-08-31 | — | Project-authored text |
| `ncvbdc_who_supplementary_manuals.txt` | ARSHA project (unofficial summary) | Project summary | 2026-08-31 | — | Project-authored text |
| `NMC_Nashik_Contacts_Health_and_Divisional_Offices.txt` | NMC | Contact directory | page timestamp 31-10-2025 11:01:13; homepage footer "Last updated on 9 March 2025" | [link](https://nmc.gov.in/home/getfrontpage/7/191/E) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_ESR_2019-20_Health_Vector_Diseases.txt` | NMC | Environmental Status Report extract | report year 2019-20; publication date not stated | [link](https://nmc.gov.in/assets/admin/upload/environment_esr_report/NMC_ESR_2019-2020.pdf) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_ESR_2020-21_Health_Vector_Diseases.txt` | NMC | Environmental Status Report extract | report year 2020-21; publication date not stated | [link](https://nmc.gov.in/assets/admin/upload/environment_esr_report/NMC_ESR_2020-2021.pdf) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_ESR_2021-22_Health_Vector_Diseases.txt` | NMC | Environmental Status Report extract | report year 2021-22; publication date not stated | [link](https://nmc.gov.in/assets/admin/upload/environment_esr_report/NMC_ESR_2021-2022.pdf) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_ESR_2022-23_Health_Vector_Diseases.txt` | NMC | Environmental Status Report extract | report year 2022-2023; publication date not stated | [link](https://nmc.gov.in/assets/admin/upload/environment_esr_report/NMC_ESR_2022-2023.pdf) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_Fogging_Schedule_July2023.txt` | NMC | Operational schedule (PDF, Marathi), structured extract | 2023-06-30 (posted date on NMC news page) | [link](https://nmc.gov.in/assets/admin/upload/download/%E0%A4%A7%E0%A5%81%E0%A4%B0_%E0%A4%AB%E0%A4%B5%E0%A4%BE%E0%A4%B0%E0%A4%A3%E0%A5%80_%E0%A4%AE%E0%A4%BE%E0%A4%B8%E0%A4%BF%E0%A4%95_%E0%A4%B6%E0%A5%87%E0%A4%A1%E0%A4%AF%E0%A5%81%E0%A4%B2%E0%A5%8D%E0%A4%A1_%E0%A4%9C%E0%A5%81%E0%A4%B2%E0%A5%88_%E0%A5%A8%E0%A5%A6%E0%A5%A8%E0%A5%A9_.pdf) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `NMC_Nashik_Health_Dept_Mosquito_Control.txt` | NMC | Official department web page (Marathi) with English translation | page timestamp 02-09-2026 18:14:56 (content cites figures up to 2010) | [link](https://nmc.gov.in/home/getfrontpage/11/11/M) | NMC Website Policy: content owned by Nashik Municipal Corporation; acknowledge source as "Nashik Municipal Corporation"; not for commercial use |
| `PMC_Dengue_Forecast_Maharashtra_Cities_Nashik.txt` | PMC | Peer-reviewed research article (extract) | 2021-11-26 | [link](https://pmc.ncbi.nlm.nih.gov/articles/PMC8661059/) | CC BY 4.0 |
| `WHO_Factsheet_Chikungunya.txt` | WHO | Fact sheet | 14 April 2025 | [link](https://www.who.int/news-room/fact-sheets/detail/chikungunya) | © World Health Organization; reuse is subject to WHO copyright, licensing and permissions terms; no page-specific CC licence asserted here; attribution required |
| `WHO_Factsheet_Dengue.txt` | WHO | Fact sheet | 21 August 2025 | [link](https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue) | © World Health Organization; reuse is subject to WHO copyright, licensing and permissions terms; no page-specific CC licence asserted here; attribution required |
| `WHO_Factsheet_Malaria.txt` | WHO | Fact sheet | 4 December 2025 | [link](https://www.who.int/news-room/fact-sheets/detail/malaria) | © World Health Organization; reuse is subject to WHO copyright, licensing and permissions terms; no page-specific CC licence asserted here; attribution required |
| `WHO_Factsheet_Vector_Borne_Diseases.txt` | WHO | Fact sheet | 26 September 2024 | [link](https://www.who.int/news-room/fact-sheets/detail/vector-borne-diseases) | © World Health Organization; reuse is subject to WHO copyright, licensing and permissions terms; no page-specific CC licence asserted here; attribution required |
| `WHO_Integrated_Vector_Management.txt` | ARSHA project (unofficial summary) | Project summary | 2026-08-31 | — | Project-authored text |
