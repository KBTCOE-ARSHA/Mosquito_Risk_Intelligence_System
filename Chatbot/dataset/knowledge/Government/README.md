# Government Resource Acquisition — NMC Nashik

> **ACQUISITION STATUS: NOTHING ACQUIRED FROM NMC.**
> No NMC ward geometry and no NMC surveillance data exist in this repository.
> `data/structured/hotspots.db` is **synthetic/demo data** from `src/seed_db.py`, not NMC data.
> This file is the single acquisition dossier for authoritative NMC inputs. It records what
> must be obtained, what to ask for, and what counts as "acquired". **Nothing here has been
> submitted to NMC, and no NMC response has been received.**

Source-link audit performed 2026-08-18. Pre-submission re-verification performed
**2026-08-18** (same day, deeper pass). Lines marked **[OFFICIAL]** were read directly from
`nmc.gov.in`; lines marked **[UNVERIFIED]** or **[UNKNOWN]** were not confirmed against an
official source and must be treated as leads, not facts.

**Headline change from the re-verification:** NMC **has** published a final 2025-26 prabhag
structure — **31 prabhags**, PDF only. See §2A. The earlier record in this file (which treated
the 2022 44-prabhag structure as the latest published material) is superseded.

---

## 1. Official NMC source channels

| Resource | URL | Status |
|---|---|---|
| NMC official website | https://nmc.gov.in/ | **[OFFICIAL]** `.gov.in` domain, verified 2026-08-18 |
| RTI / माहिती अधिकार page | https://nmc.gov.in/home/getfrontpage/25/182/M | **[OFFICIAL]** hosts 19 RTI manuals incl. `Details-of-Information-Officer-and-Assistant-Information-and-Appellate-Authority.pdf` |
| Town Planning department — नगर नियोजन / भूसंपादन विभाग | https://nmc.gov.in/home/getfrontpage/94/11/M | **[OFFICIAL]** Head: Shri Ritesh Arun Chavan, उप संचालक नगररचना (Deputy Director of Town Planning) · **adtp@nmc.gov.in** · mobile 9004491526. **No GIS cell or IT/mapping unit is separately identified on this page.** |
| **Election 2025-26 — FINAL prabhag structure** | https://nmc.gov.in/home/getfrontpage/246/246/M | **[OFFICIAL]** नाशिक मनपा अंतिम प्रभाग रचना सार्वत्रिक निवडणुक २०२५-२०२६ — **31 prabhags**, page last updated 04-01-2026 |
| Election 2025-26 — same final material, earlier listing | https://nmc.gov.in/home/getfrontpage/239/239/M | **[OFFICIAL]** identical file set, page last updated 07-10-2025 |
| Election 2025-26 — draft prabhag structure | https://nmc.gov.in/home/getfrontpage/235/182/E | **[OFFICIAL]** प्रारूप अधिसूचना dated 22/8/2025, 31 draft prabhag maps, page last updated 22-08-2025 |
| Ward formation 2022 (previous delimitation) | https://nmc.gov.in/home/getfrontpage/187 | **[OFFICIAL]** 44 prabhag maps, page last updated 19-05-2022 — **superseded**, but needed for concordance |
| RTI officers — Administration Dept only | https://nmc.gov.in/assets/admin/upload/download/Details-of-Information-Officer-and-Assistant-Information-and-Appellate-Authority.pdf | **[OFFICIAL]** readable; scoped to प्रशासन विभाग under §4(1)(b)(xvi). **Contains no Town Planning, GIS, or Health row** |
| RTI officers — corporation-wide order | https://nmc.gov.in/assets/admin/upload/download/RTI_Officer.pdf | **[OFFICIAL]** — **now read**. A scanned signed आदेश, जा.क्र. आस्था/वशि/कार्या-१०/२६०/२०२२ dated **११/०२/२०२२**, superseding references 2-8, designating Assistant PIOs / PIOs / First Appellate Authorities **by post (not by name)** across 43 departments. Cross-check in §4.3a |
| RTI officers — **Town Planning department** | https://nmc.gov.in/assets/admin/upload/download/tprtiinfo/17_माहिती_अधिकारी_व_सहाय्यक_माहिती_आणि_अपिलीय_प्राधिकारी_यांचा_तपशिल.pdf (linked from https://nmc.gov.in/home/getfrontpage/96/96/M) | **[OFFICIAL]** — **now read in full**, see §4.3a. Titled कलम ४(१)(ब)(सोळा), covering नगररचना विभाग. *(Correction: the earlier record called this an image-only scan. It is not. Its glyphs are drawn as vector outlines with the ToUnicode CMap stripped, so text extraction yields nothing; the pages were rendered with the already-installed `pypdfium2` and read visually. No software was installed.)* **The document carries no visible date or version — its currency is [UNKNOWN].** |
| RTI application fee | — | **[UNKNOWN] after a second attempt.** No amount is published on the NMC RTI page, the RTI-by-department page, the downloads page, the Town Planning officer document, the Maharashtra RTI Online portal, or its FAQ (which refers only to "the prescribed RTI fee"). The **Maharashtra RTI Rules, 2026** (notified 07-07-2026) are referenced by the portal; the only related document reachable, `MH_RTI_Rules_2026_corrigendum.pdf`, is a **translation corrigendum** carrying no fee schedule. The ₹10 in §4.1 is **unverified and possibly superseded** |
| RTI fee — BPL exemption | https://rtionline.maharashtra.gov.in/FAQ-RTI-Online.pdf | **[OFFICIAL]** "The BPL applicants are not required to pay any fees as per the RTI Rules, 2012", on attaching a BPL certificate |
| Filing channel for NMC | https://rtionline.maharashtra.gov.in/FAQ-RTI-Online.pdf | **[OFFICIAL]** — **the Maharashtra online RTI portal cannot be used for NMC.** It accepts applications "to only the Government Departments and Public Authorities of Government of Maharashtra", and "In the first phase, this facility is available for the Departments and Public Authorities of Mantralaya only and not for the Field Offices." **File physically with NMC** |
| Reuse / copyright policy | — | **[UNKNOWN]** no reuse, reproduction, or open-data policy found anywhere on nmc.gov.in. The only rights statement present is the site footer: **"All rights reserved. Nashik Municipal Corporation."** |
| NMC GIS web application | http://115.124.106.95/NMC/Web.aspx | **[OFFICIAL]** link published on the NMC homepage; **HTTP-only, not reachable over HTTPS from this environment — capabilities unverified** |
| Downloads section | https://nmc.gov.in/home/getfrontpage/26/122/M | **[OFFICIAL]** |
| Revised Draft Development Plan | https://nmc.gov.in/home/getfrontpage/65/65/M | **[OFFICIAL]** DP maps — planning geometry, not ward geometry |
| Postal address | Nashik Municipal Corporation, Rajiv Gandhi Bhavan, Sharanpur Road, Nashik | **[OFFICIAL]** |
| Phone | 0253 - 2575631 / 2 / 3 / 4 | **[OFFICIAL]** |
| Ward committees (6) | Nashik (E), Nashik (W), Nashik Road, Panchavati, CIDCO, Satpur | **[OFFICIAL]** |
| `nashikcorporation.in` | — | **[UNVERIFIED]** previously cited in this file; returned no content on 2026-08-18 and could not be confirmed as an NMC domain. **Use `nmc.gov.in`.** |

Other government portals (not NMC): Maharashtra Public Health https://arogya.maharashtra.gov.in/ ·
IDSP/IHIP https://ihip.nhp.gov.in/ · NHM Maharashtra https://www.nrhm.maharashtra.gov.in/

---

## 2. Required authoritative datasets

### A. Ward geometry — REQUIRED, NOT ACQUIRED (`DS-060`)

Acceptable forms, in descending order of preference:

1. **Official NMC GIS/vector boundary** (shapefile, GeoJSON, GeoPackage, KML) — no georeferencing
   step, no digitization error. Ask Town Planning / the GIS cell first; the NMC GIS web
   application above indicates an internal GIS exists, but whether it can export boundaries
   is **unverified**.
2. **Official georeferenced or coordinate-aware NMC map** (GeoTIFF, geo-PDF, or a PDF carrying
   a printed coordinate grid) — georeferencing becomes measurable rather than estimated.
3. **Official high-resolution raster** suitable for measured georeferencing — the fallback, and
   the only form currently known to be published (see below).

**Official published source — [OFFICIAL], current, but PDF only:**

NMC has published the **final** 2025-26 prabhag structure. Verified on two official pages
carrying the same file set:

- https://nmc.gov.in/home/getfrontpage/246/246/M — नाशिक मनपा अंतिम प्रभाग रचना सार्वत्रिक निवडणुक २०२५-२०२६, page last updated **04-01-2026**
- https://nmc.gov.in/home/getfrontpage/239/239/M — same files, page last updated 07-10-2025

Files published (all **PDF**, directory `/assets/admin/upload/download/nmcelection2025-26_final/`):

| Label | File |
|---|---|
| अधिसूचना (notification) | `NMC_election_2025_adhisuchana.pdf` |
| राजपत्र (gazette) | `राजपत्र.pdf` |
| एकत्रिक प्रभाग रचना नकाशा (consolidated map) | `NASHIK_2025_ALL_MAP_PDF_final.pdf` |
| प्रभाग 1-31 (individual maps) | `1.pdf` … `31.pdf` |
| सूचनापत्र (notice) | `सूचनापत्र.pdf` |

The earlier draft stage is also published: https://nmc.gov.in/home/getfrontpage/235/182/E,
प्रारूप अधिसूचना dated **22/8/2025**, 31 draft prabhag maps under `/nmcelection2025-26/`.

**Terminology NMC uses: प्रभाग (prabhag). Count in the current final structure: 31.**

**What this does and does not settle:**

- It settles **which structure is current** and that official maps exist.
- It does **not** provide vector/GIS data. Every published file is a PDF. Whether NMC holds the
  underlying vector boundaries used to produce these maps is **[UNKNOWN]** — and that is the
  first question of the §4.3 request. **A published PDF map is not a reason to stop asking for
  the vector layer.**
- Nothing has been downloaded into this repository, and none of these PDFs has been inspected
  for resolution, scale, coordinate grid, or georeferencing suitability.
- The notification and gazette **numbers** could not be read (the PDFs were not opened), so the
  order/gazette reference establishing the structure remains **[UNKNOWN]**.

**Previous delimitation, for concordance:** https://nmc.gov.in/home/getfrontpage/187 publishes
the **2022** structure — **44** prabhag maps, `Final _Ward_foramtion_2022.pdf`, 9 appendices,
page last updated 19-05-2022. The unit count therefore changed **44 → 31** between the 2022 and
2025-26 delimitations, which makes an official concordance essential before any historical data
is mapped to current boundaries (§2C, and §4.3 Part D).

Metadata that **must** accompany whatever is supplied:

| Field | Why it is required |
|---|---|
| Issuing department | Provenance; distinguishes Town Planning / GIS cell / Election branch |
| Publication or version date, and gazette/notification number | Fixes which delimitation the geometry represents |
| Delimitation year the geometry represents | 2022 and 2025–26 are different boundary sets |
| Ward/prabhag numbering scheme, and whether prabhags are multi-member | Determines the join key |
| Ward/prabhag names in Marathi **and** English, with transliteration | The demo DB uses English names only |
| Zone / ward-committee mapping | Six committees are official; ward→committee assignment is not |
| CRS / projection (e.g. EPSG code, or "WGS 84", "UTM 43N") | Without it, reprojection is guesswork |
| Scale (e.g. 1:5000) and sheet size | Determines achievable positional accuracy |
| File format and resolution (DPI for rasters) | Determines whether georeferencing is viable at all |
| Survey basis / source of the linework (DP sheets, city survey, total station, satellite) | Sets the accuracy ceiling |
| Licensing and derivative-use permission | See §5 — currently `LICENSE STATUS: UNKNOWN` |

### B. Surveillance data — REQUIRED, NOT ACQUIRED

Minimum needed to replace the synthetic values in `hotspots.db` with something authoritative.
**The fields below are what a geographic demo would require — they are not a claim that NMC
holds them in this form.** Which of these actually exist, at what granularity, and in what
format is precisely what the request in §4 must establish.

| Field | Required for | Obtainable? |
|---|---|---|
| Ward/prabhag identifier (number **and** name, as used by NMC) | The spatial join — without it nothing maps | **Unknown — must ask** |
| Delimitation year the ward identifier refers to | Prevents joining 2025–26 geometry to pre-2022 records | **Unknown — must ask** |
| Reporting period (month + year, or week) | Time filtering, trends | Likely; format unknown |
| Surveillance metric name | Labelling | Likely |
| Metric value | The measurement itself | Likely |
| Metric definition / formula and denominator | A "House Index" without its denominator is not interpretable | **Unknown — must ask explicitly** |
| Collection method and sample size (houses/containers inspected) | Distinguishes a survey from an estimate | **Unknown — must ask** |
| Source department and report/publication date | Provenance and citation | Should be requestable |
| Geographic scope of each record (whole ward, sub-locality, point) | Determines whether ward-level joining is even valid | **Unknown — must ask** |
| Data format (Excel/CSV/PDF/scanned paper) | Determines ingestion effort | **Unknown — must ask** |

Do not assume the demo DB's columns (`house_index`, `breteau_index`, `container_index`,
`pupal_index`, `dengue_cases`, `malaria_cases`, `chikungunya_cases`) correspond to fields NMC
actually publishes. Those columns were invented by `src/seed_db.py`.

### C. Boundary compatibility — must be verified BEFORE any join

> **`ward_id` 1..31 in `hotspots.db` is NOT evidence of NMC compatibility — and the fact that
> the counts now coincide changes nothing.**
>
> NMC's current final 2025-26 structure has **31 prabhags** **[OFFICIAL]**. The demo database
> also has 31 `ward_id`s. **This is a coincidence of cardinality, not a verified correspondence.**
> The demo values were produced by `src/seed_db.py` from a hardcoded 31-name list invented for
> demonstration; no NMC prabhag list was consulted when that list was written, and the demo ward
> names have never been compared against NMC's official prabhag names.
>
> Two numbers being equal is not a join key. Before anything is joined, the **names, numbering,
> and boundaries** must be checked against the official notification — see the checklist below.
> Note also that the 2022 structure had **44** prabhags, so any pre-2025-26 record cannot be
> assumed to sit inside a current prabhag at all.
>
> *(This paragraph previously argued the opposite — that 31 could not match NMC because NMC had
> 44. That was based on the 2022 delimitation and is superseded. The conclusion is unchanged:
> compatibility is unproven either way.)*

Before joining any surveillance data to ward geometry, verify and record:

- [ ] **Ward numbering** — does the surveillance identifier use the same scheme as the geometry (prabhag no., electoral ward no., health/sanitary ward no.)? These are frequently different systems within one municipality.
- [ ] **Ward names** — exact match after transliteration, including localities listed per ward.
- [ ] **Ward count** — geometry feature count == distinct identifiers in the surveillance data.
- [ ] **Zone / ward-committee mapping** — confirmed against NMC's own assignment, not inferred.
- [ ] **Boundary version/year** — geometry delimitation year == the delimitation the surveillance records were reported under.
- [ ] **Historical compatibility** — for any record predating the current delimitation, NMC's own concordance between old and new wards. **Never assume records carry forward across a delimitation.** If no concordance exists, pre-delimitation records cannot be mapped to current boundaries, and that limitation must be stated wherever the data is displayed.
- [ ] **Coverage** — every geometry feature has data, and every data row has a feature; unmatched rows are reported, never silently dropped.

---

## 3. Existing vs missing acquisition material

**Existing:** the RTI template in §4.1 (health/entomology focus, four items). That is all.

**Missing, and added in §4 below:**

- No request for **ward-boundary geometry in a GIS format** — the old template asked only for "geo-tagged data or maps" of hotspot areas, which does not ask for boundaries at all.
- No request addressed to **Town Planning / the GIS cell** — vector boundaries and the GIS application sit there, not with the Health Department.
- No request for **CRS, scale, survey basis, or resolution** — without these a raster may be unusable and there is no way to know before it arrives.
- No request for the **delimitation year / notification number** the data refers to.
- No **licensing or derivative-use** question at all — the reason `DS-060` reads `LICENSE STATUS: UNKNOWN`.
- No request for **metric definitions, denominators, or collection method**.
- No request for an **old↔new ward concordance** table.
- No **acceptance criteria**, so a partial or unusable response could be mistaken for success (§6).

---

## 4. Request drafts — **DRAFT ONLY, NOT SUBMITTED**

> Fill in applicant details, verify the current fee and the correct PIO from
> `Details-of-Information-Officer-and-Assistant-Information-and-Appellate-Authority.pdf`
> on the RTI page, then submit through the applicant's own channel. **Do not treat any text
> below as a response received from NMC.**

### 4.1 Existing RTI template — Health / vector surveillance (unchanged, still valid)

```
To,
The Public Information Officer (PIO) / Health Officer
Nashik Municipal Corporation (NMC)
Rajiv Gandhi Bhavan, Sharanpur Road,
Nashik, Maharashtra - 422002

Subject: Application under the Right to Information Act, 2005

Dear Sir/Madam,

I am requesting the following information regarding vector-borne disease surveillance in Nashik under the RTI Act, 2005:

1. Month-wise and Ward-wise reported cases of Dengue, Malaria, and Chikungunya within the NMC jurisdiction for the past 5 years (2019 to present).
2. Month-wise and Ward-wise data on mosquito breeding sites identified and neutralized by the NMC vector control teams during the same period.
3. Details of entomological surveys (such as House Index, Container Index, and Breteau Index) conducted at the ward level during the pre-monsoon and monsoon seasons for the past 5 years.
4. Any geo-tagged data or maps of high-risk / hotspot areas identified for vector-borne diseases in Nashik.

I have attached/paid the requisite fee of Rs. 10/- for this application. Please provide the information in a digital format (Excel/CSV/PDF) if available.

Thank you.

Sincerely,
[Your Name]
[Your Address]
[Your Contact Information]
```

### 4.2 ADDITIONAL items to append to 4.1 — surveillance provenance

```
5. For each surveillance metric supplied above, the definition and formula used by NMC,
   including the denominator (e.g. number of houses inspected, containers inspected),
   and the sample size for each reported figure.
6. The method and periodicity of collection (routine survey, outbreak response, campaign),
   and the department or unit that recorded each dataset.
7. The ward numbering scheme used in these records — specifically whether the ward
   identifier refers to the electoral prabhag numbering, the health/sanitary ward
   numbering, or another scheme, and the delimitation year that numbering belongs to.
8. Whether the records are held ward-wise only, or at any finer geographic unit
   (locality, sub-ward, or point/GPS location).
9. A concordance or mapping table between the ward numbering used in these records and
   the currently notified prabhag/ward structure, if the boundaries have changed during
   the period covered.
10. The format in which the records are held (Excel/CSV/database/PDF/paper registers).
```

### 4.3 Request to NMC Town Planning / GIS cell — ward geometry

> # DRAFT — NOT SUBMITTED

**Status:** final draft, awaiting human review. Nothing has been sent to NMC, and no NMC
response has been received. This is the request that unblocks Phase 5.5 (see §7).

**Why separate from 4.1/4.2:** ward geometry, CRS, and the GIS application are Town Planning /
GIS-cell holdings, not Health Department holdings. Address it to the PIO for the Town Planning
Department (https://nmc.gov.in/home/getfrontpage/94/11/M).

**Scope discipline:** this request asks for authoritative ward geometry and its provenance, and
nothing else. It does not ask for citizen data, GPS traces, hotspot locations, or any validation
of this project's demo data.

**Before sending, a human must confirm** (re-verified 2026-08-18; only genuinely unresolved
items remain):

- [ ] **RTI fee — [UNKNOWN].** Checked twice, against NMC and Maharashtra sources; no figure is
      published on any of them. The Maharashtra RTI Online FAQ refers only to "the prescribed
      RTI fee", and the **Maharashtra RTI Rules, 2026** (notified 07-07-2026) supersede the older
      rules the historical ₹10 came from. **Confirm by telephone on the numbers in §4.3a, or at
      the NMC RTI counter, before paying.** `Rs. [verify current fee]` is retained in the letter
      deliberately — a live placeholder, not an oversight.
      *(Verified: BPL applicants pay no fee, on attaching a BPL certificate.)*
- [ ] **Filing must be physical — [OFFICIAL].** The Maharashtra RTI Online portal is **not**
      available for NMC: it serves State departments and, in its first phase, Mantralaya only,
      "not for the Field Offices". Submit by post or in person at the address in the letter. The
      Town Planning officer list publishes **no email addresses**, so email is not an option.
- [ ] **Filing language — a human decision, deliberately not made here.** The letter is drafted
      in **English**. Every source document (officer lists, अधिसूचना, राजपत्र) is in Marathi, and
      a Marathi application will likely be handled faster and more completely. **Choose: file in
      English as drafted, or have it translated into Marathi first.**
- [ ] **Which PIO to address — a judgement call, not a lookup.** The Town Planning PIOs are
      **resolved and listed in §4.3a**, but they are divided **by geographic area (शिवार)**, not
      by subject. A city-wide prabhag-boundary request does not sit within any single PIO's
      कार्यकक्षा. Decide between: (a) addressing the department generically and relying on the
      Section 6(3) transfer clause already in the letter; (b) addressing the PIO for the city
      core; or (c) filing parallel applications. **Option (a) is the drafted default.**
- [ ] **Confirm the officer list is current.** The source document shows no date or version.
- [ ] **Whether to copy the IT department.** Resolved in part: the corporation-wide order lists
      **माहिती व तंत्रज्ञान विभाग (Information & Technology)** as its own public authority unit
      with PIO **संचालक, माहिती व तंत्रज्ञान विभाग** (§4.3a). If the NMC GIS web application and
      any vector layer behind it sit with IT rather than Town Planning, that is the office that
      holds them. Decide whether to file one application to Town Planning relying on the
      Section 6(3) transfer clause, or parallel applications to both. **One application with
      6(3) is the drafted default.**
- [ ] applicant name, address, contact details, and date
- [ ] whether to file in Marathi (likely to get a faster and more complete response)

**Verified department contact** (https://nmc.gov.in/home/getfrontpage/94/11/M, 2026-08-18) —
useful for a preliminary telephone/email enquiry, **but this is the department head, not a
confirmed PIO**: नगर नियोजन / भूसंपादन विभाग · Shri Ritesh Arun Chavan, उप संचालक नगररचना
(Deputy Director of Town Planning) · **adtp@nmc.gov.in** · mobile 9004491526.

#### 4.3a Town Planning RTI authorities — [OFFICIAL], read 2026-08-18

Source: `.../tprtiinfo/17_माहिती_अधिकारी_व_सहाय्यक_माहिती_आणि_अपिलीय_प्राधिकारी_यांचा_तपशिल.pdf`,
headed **कलम ४(१)(ब)(सोळा)** — "नाशिक महानगरपालिकेच्या नगररचना विभाग अखत्यारीतील माहिती अधिकारी,
सहाय्यक माहिती अधिकारी आणि अपिलीय प्राधिकारी यांची तपशिलवार माहिती". **The document shows no date
or version, so whether it is current is [UNKNOWN].**

**जनमाहिती अधिकारी (Public Information Officers)** — all four hold the post उप अभियंता (Deputy
Engineer); jurisdiction is **geographic, by शिवार**:

| # | PIO | कार्यकक्षा (jurisdiction), abbreviated |
|---|---|---|
| १ | अनिल सु. नरसिंगे | नरयो क्र. १; नाशिक गावठाण (north of the Godavari); नगररचना योजना क्र. २; आनंदवली शिवार; area west of NH (सिडको, गोविंद नगर परिसर) |
| २ | भिमा पां. खोडे | गंगापूर, पिंपळगाव बहुला, सातपूर, अंबड, कामटवाडे, चुंचाळे, पाथर्डी शिवार (incl. राणे नगर, चेतना नगर परिसर) |
| ३ | दौलत वा. घुले | मखमलाबाद, म्हसरुळ, आडगांव, नांदूर-मानूर शिवार; नाशिक शिवारातील पंचवटी क्षेत्र |
| ४ | प्रशांत द. पगार | देवळाली, चेहेडी, विहीतगांव, चाडेगांव, दसक, पंचक, वडनेर दुमाला, वडाळा, आगरटाकळी शिवार; area from कन्नमवार पुल to द्वारका / विजय-ममता चौक, south of the Godavari |

**सहाय्यक माहिती अधिकारी (Assistant PIOs)** — 13 listed, posts सहायक अभियंता / शाखा अभियंता /
कनिष्ठ अभियंता, again split by शिवार: रविंद्र प्रेमराज पाटील · रमेश पांडुरंग पाटोळे · सुभाष मोहन आहेर ·
नवनीत विश्वासराव भामरे · गोकुळदास पांडुरंग मिरगणे · नरेंद्र पंडीतराव शिंदे · गोकुळ पुंडलिक पगारे ·
सुरेश भिकनराव पाटील · रुपेंद्रकुमार गंगाधर चव्हाण · दत्तात्रय खंडु शिंगाडे · संजय अरुण गावित.
(सुभाष मोहन आहेर and गोकुळदास पांडुरंग मिरगणे each appear twice, for different areas.)

**अपिलीय अधिकारी (First Appellate Authorities)** — jurisdiction is **department-wide**, split by
subject, and is the only subject-based split in the document:

| # | Appellate Authority | अधिकार पद | कार्यकक्षा |
|---|---|---|---|
| १ | आकाश टि. बागूल | सहायक संचालक, नगररचना | matters of the whole नगररचना विभाग connected with the **development plan** — अभिन्यांस (layouts), **TDR, DP** etc. |
| २ | पांडुरंग भा. चव्हाण | कार्यकारी अभियंता, नगररचना | **all other** matters of the whole नगररचना विभाग |

**Common address and numbers** (given for the PIOs and both appellate authorities):
नाशिक महानगरपालिका, नगररचना विभाग, मुख्यालय, तिसरा मजला, राजीव गांधी भवन, शरणपुर रोड, नाशिक-४२२००२ ·
दुरध्वनी 2575631 / 2575632 / 2577921 / 2577923 / 2578479 / 2578872 · **PBX 543** ·
फॅक्स 0253-2577936 / 2315704. PIO ४ and Assistant PIOs 11-13 additionally list the
विभागीय कार्यालय, नाशिकरोड (तिसरा मजला, दुर्गा गार्डन शेजारी, नवीन प्रशासकीय इमारत, महात्मा गांधी रोड).

**No email addresses are published for any of these officers** — the ई-मेल आयडी column reads
`--`. Filing is therefore postal or in person, unless the Maharashtra online portal accepts
applications for NMC (itself **[UNKNOWN]**).

**Cross-check — corporation-wide order** (`RTI_Officer.pdf`, आदेश जा.क्र. आस्था/वशि/कार्या-१०/
२६०/२०२२ dated **११/०२/२०२२**), which designates officers **by post** for 43 departments. The
rows that matter here:

| # | विभाग | सहाय्यक जनमाहिती अधिकारी | जनमाहिती अधिकारी | प्रथम अपिलीय अधिकारी |
|---|---|---|---|---|
| ३२ | **नगरनियोजन** | सहायक अभियंता / शाखा अभियंता / कनिष्ठ अभियंता (नगर नियोजन) | **उपअभियंता (नगर नियोजन)** | **सहायक संचालक नगरनियोजन विभाग** |
| ३५ | **माहिती व तंत्रज्ञान विभाग** | वरिष्ठ लिपिक / कनिष्ठ लिपिक | **संचालक माहिती व तंत्रज्ञान विभाग** | अधिक्षक अभियंता (यांत्रिकी) |
| २५ | सार्वजनिक आरोग्य (वैद्यकिय) विभाग, मुख्यालय | वरिष्ठ लिपिक / कनिष्ठ लिपिक | सहाय्यक वैद्यकिय आरोग्य अधिकारी | आरोग्य (वैद्यकिय) अधिकारी |
| २६ | सार्वजनिक आरोग्य (वैद्यकिय) विभाग (रुग्णालय) | वरिष्ठ लिपिक / कनिष्ठ लिपिक | वैद्यकिय अधिकारी संबंधीत रुग्णालय | आरोग्य (वैद्यकिय) अधिकारी |

**The two sources agree** on Town Planning: the posts in row ३२ match the department document
exactly — PIOs at उप अभियंता level, Assistant PIOs at सहायक / शाखा / कनिष्ठ अभियंता level, and
सहायक संचालक as appellate authority.

**One discrepancy, minor:** the 2022 corporation order names **one** appellate authority for
नगरनियोजन (सहायक संचालक). The department document lists **two**, split by subject — सहायक संचालक
for development-plan matters and कार्यकारी अभियंता for everything else. The department document
is undated, so it cannot be established which is later. Treat सहायक संचालक (आकाश टि. बागूल) as
the appellate authority for boundary/DP matters, which both sources support.

**Rows २५ and २६ apply to the §4.1/§4.2 health request**, not to this one — the PIO there is the
सहाय्यक वैद्यकिय आरोग्य अधिकारी, with the आरोग्य (वैद्यकिय) अधिकारी as appellate authority.

**Reading this against the request:** ward/prabhag boundaries are city-wide and are not a
शिवार-specific matter, so no single PIO's कार्यकक्षा covers them. The letter below is therefore
addressed to the department's Public Information Officer generically and carries an explicit
Section 6(3) transfer request. Note also that boundary geometry most plausibly sits with
**development-plan work** — the subject scope of appellate authority आकाश टि. बागूल — which is
worth knowing if a first appeal becomes necessary.

```
To,
The Public Information Officer (जनमाहिती अधिकारी),
Town Planning Department (नगररचना विभाग),
Nashik Municipal Corporation,
Head Office, Third Floor, Rajiv Gandhi Bhavan,
Sharanpur Road, Nashik, Maharashtra - 422002
Tel: 0253-2575631 / 2575632 / 2577921 / 2577923 / 2578479 / 2578872 (PBX 543)

Subject: Application under the Right to Information Act, 2005 —
         ward/prabhag boundary data, associated metadata, and terms of use

Dear Sir/Madam,

I am requesting the following information under the Right to Information Act, 2005. The
request concerns the ward/prabhag boundaries of the Nashik Municipal Corporation area and
the information needed to use them correctly. It is intended for a non-commercial research
and demonstration software project on vector-borne disease information for Nashik.

As this request concerns the ward/prabhag structure of the entire Corporation area rather than
any single ward or शिवार, it is addressed to the Town Planning Department generally. I request
that it be placed before whichever Public Information Officer or officers hold the information
sought.

PART A - Current ward structure and its authority

1. Does the Corporation hold the ward/prabhag boundaries in a digital geographic (GIS)
   format? Please state yes or no, and if yes, in which format(s), and with which department
   or cell they are held.

   I note that the Corporation has published the final prabhag structure for the general
   election 2025-26 as PDF maps (नाशिक मनपा अंतिम प्रभाग रचना सार्वत्रिक निवडणुक २०२५-२०२६).
   This question concerns the underlying digital boundary data from which those maps were
   prepared, not the PDF maps themselves.

2. Please confirm that the प्रभाग structure published as "अंतिम प्रभाग रचना सार्वत्रिक
   निवडणुक २०२५-२०२६" is the currently authoritative ward/prabhag structure for the
   Corporation area, and that it remains in force as on the date of this application.

3. Please provide the number and date of the अधिसूचना (notification) and the राजपत्र (gazette
   entry) that established that structure.

4. If the structure has been further revised, or is under revision, please state the current
   stage of that process and the date on which any revised structure was, or is expected to
   be, notified.

PART B - The boundary data itself

5. Please provide the currently authoritative ward/prabhag boundaries in a digital geographic
   format - for example GeoJSON, Shapefile (.shp with .shx/.dbf/.prj), GeoPackage (.gpkg),
   KML, or CAD (DWG/DXF) - including any such dataset used to prepare the published prabhag
   maps, and any such dataset used by the Corporation's own GIS application.

6. If the boundaries are also, or instead, held as a georeferenced PDF or other
   coordinate-aware map file, please provide that.

7. If neither of the above can be provided, please provide the official ward/prabhag maps as
   high-resolution digital images or PDFs suitable for georeferencing.

8. Please state whether the boundary data is available through the Corporation's GIS portal
   or any public data portal, and the procedure by which it may be obtained.

PART C - Metadata required to use the data correctly

9. For whichever of items 5 to 7 is supplied, please provide the following, where applicable:

   (a) the delimitation year the boundaries represent;
   (b) the notification/order number and date the boundaries correspond to;
   (c) confirmation that the boundaries supplied are the current ones;
   (d) the ward/prabhag numbering scheme used, and whether a prabhag returns more than one
       member;
   (e) the official ward/prabhag names, in Marathi and in English;
   (f) the mapping of each ward/prabhag to its ward committee / zone (Nashik East, Nashik
       West, Nashik Road, Panchavati, CIDCO, Satpur);
   (g) the coordinate reference system, projection, and datum (for example an EPSG code,
       WGS 84, or UTM Zone 43N), and for a map sheet, whether a coordinate grid is printed
       on it;
   (h) the map scale and sheet size;
   (i) the survey or data source from which the boundary linework was derived (for example
       Development Plan sheets, city survey records, total-station survey, or satellite
       imagery);
   (j) the publication or version date of the data;
   (k) the file format, and for images or scans, the resolution in DPI.

PART D - Structure and historical compatibility

10. Please confirm the number of units in the current structure and the term the Corporation
    uses for them. The published final 2025-26 material appears to comprise 31 प्रभाग; please
    confirm this, and state whether each प्रभाग returns one member or more than one.

11. The ward formation published in 2022 appears to have comprised 44 प्रभाग, and the current
    structure 31. Please provide any official concordance, mapping table, or correspondence
    statement between the 2022 prabhag numbers and the current prabhag numbers.

12. Please state the earliest delimitation for which the Corporation holds boundary data, and
    in what form it is held.

13. Please state whether the Corporation's health, sanitation, or vector-control records use
    the same प्रभाग numbering as the electoral structure, or a separate ward numbering; and if
    separate, provide the mapping between the two.

PART E - Terms of use

I note that the Corporation's website carries the statement "All rights reserved. Nashik
Municipal Corporation." and that I could not locate any published policy on reuse,
reproduction, or derivative works. I therefore ask the following explicitly.

14. May the map or boundary data supplied under this application, and the prabhag maps
    published on the Corporation's website, be used in a non-commercial research and
    demonstration software project?

15. May geometry that is digitized or otherwise derived from that map or data be stored
    within such a project?

16. May that derived geometry be published or redistributed - for example displayed in a
    publicly accessible web map, or included in a publicly accessible source-code repository?
    If so, subject to what conditions?

17. What attribution does the Corporation require for the supplied data, and for any geometry
    derived from it?

18. Is separate written permission, a licence, a data-sharing agreement, or a memorandum of
    understanding required before derived geometry may be stored or redistributed? If so,
    please state the procedure to obtain it and the office to approach.

19. Is any of the above restricted to non-commercial, academic, or internal-government use;
    and may the source map itself be redistributed, or only products derived from it?

20. Does the Corporation publish any policy on the reuse or reproduction of material from its
    website? If so, please provide it.

I request the information in digital format wherever it is held in that form.

If any part of this request is held by another department or office of the Corporation - for
example, if the digital boundary data is maintained by the office responsible for the
Corporation's geographic information system rather than by the Town Planning Department - I
request that the relevant part be transferred to the appropriate Public Information Officer
under Section 6(3) of the Right to Information Act, 2005, and that I be informed of the
transfer.

I have attached/paid the requisite fee of Rs. [verify current fee] for this application.

Thank you.

Sincerely,
[Your Name]
[Your Address]
[Your Contact Information]
[Date]
```

**On the response - do not skip this.** Nothing may be marked acquired until the §6 acceptance
criteria are met. An affirmative answer to items 14-16 must be **in writing** before any derived
geometry is published, and `DS-060` keeps `LICENSE STATUS: UNKNOWN` until then — the site footer
"All rights reserved" is if anything a reason for more caution, not less. A reply that
supplies maps but leaves Part C or Part E unanswered is a **partial response** - record it as
such and file a follow-up, rather than treating the maps as usable.

---

## 5. Licensing and derivative-geometry questions — ask explicitly

`DS-060` is recorded as `LICENSE STATUS: UNKNOWN` in `dataset/metadata/licenses.csv` and stays
that way until answered **in writing**. Publication on a public website is not a licence.

**Re-verified 2026-08-18:** no reuse, reproduction, open-data, or derivative-works policy could
be found anywhere on nmc.gov.in. The only rights statement located is the site footer,
**"All rights reserved. Nashik Municipal Corporation."** That is not permission — it points the
other way. `LICENSE STATUS: UNKNOWN` stands, and the fact that 31 prabhag map PDFs are freely
downloadable must **not** be read as permission to redistribute geometry traced from them.
These questions are put to NMC as Part E (items 13-18) of the §4.3 request draft; keep the
two in sync if either is edited.

1. Under what terms may the supplied maps or boundary data be used?
2. May geometry **digitized or derived** from the supplied maps be stored and used in a
   software application? Derived geometry is the specific question — permission to view or
   download a map is not permission to redistribute a traced boundary.
3. May that derived geometry be **published or redistributed** (e.g. in a public web map, or
   in a public code repository)? If yes, under what attribution and any conditions?
4. Is any use restricted to non-commercial, academic, or internal-government purposes?
5. What attribution string does NMC require? (Default retained meanwhile:
   `Source: Nashik Municipal Corporation`.)
6. Is the source map itself redistributable, or may only derived products be shared?
7. Is there a data-sharing agreement, MoU, or licence document that should be executed?
8. Whom should later users contact to re-confirm these terms?

Until 1–8 are answered in writing: do not publish derived geometry, do not redistribute the
source map, and keep `LICENSE STATUS: UNKNOWN` in the metadata.

---

## 6. Acceptance criteria — when may a dataset be marked ACQUIRED?

A row in `dataset/metadata/dataset_inventory.csv` may move from `recommended = planned` to
acquired **only when every box below is ticked**. Anything less stays `planned`.

**Ward geometry (`DS-060`)**
- [ ] The file is on disk under `dataset/gis/`, opens, and is non-empty.
- [ ] It came from NMC or an NMC-published URL — recorded with the exact URL, retrieval date, file size, and SHA-256.
- [ ] The issuing department and the notification/gazette number + date are recorded.
- [ ] The delimitation year the geometry represents is recorded.
- [ ] CRS/projection is stated by the source, or (for a raster) scale and DPI are recorded and the absence of a CRS is stated explicitly.
- [ ] Ward/prabhag count and numbering scheme are recorded and match the notification.
- [ ] Licensing answered in writing per §5, or the row keeps `LICENSE STATUS: UNKNOWN` and derived geometry stays unpublished.
- [ ] `dataset/gis/README.md`, the inventory row, `quality_scores.csv`, and `licenses.csv` are all updated in the same change.
- [ ] Quality scores are assigned from inspection of the actual file — never by assumption.

**Surveillance data**
- [ ] The file is on disk, opens, and is non-empty.
- [ ] Source department, report/publication date, and RTI reference (if applicable) are recorded.
- [ ] Ward identifier scheme **and its delimitation year** are recorded.
- [ ] Each metric has a definition and denominator from NMC, not inferred.
- [ ] Coverage (wards × periods present vs expected) is recorded, including gaps.
- [ ] `hotspots.db` is **not** overwritten in the same step — real data must land in a separate, clearly named store while the synthetic demo DB is retired deliberately, with `README.md`, `DATASET.md`, and `ARCHITECTURE.md` updated together.

**Never** mark a dataset acquired on the strength of a download instruction, a URL, an email
promising data, or a partial response.

---

## 7. What must happen before Phase 5.5 (GIS proof of concept) resumes

In order. Each step is blocked by the one above it.

1. **Confirm the current delimitation with NMC** — largely answered by the 2026-08-18
   re-verification: NMC publishes a **final 2025-26 structure of 31 प्रभाग** **[OFFICIAL]**.
   What remains is the **notification/gazette number and date** (the PDFs were not opened) and
   written confirmation that it is in force — §4.3 Part A items 2-3.
2. **Obtain the ward geometry** in the best available form (§2A preference order), with its
   metadata block complete.
3. **Get licensing answered in writing** (§5). Until then no derived geometry may be published.
4. **Install a reproducible GIS toolchain** (QGIS/GDAL) — currently none is installed and
   `requirements.txt` declares no GIS dependency. Only then can residuals and RMS be measured
   rather than asserted.
5. **Obtain authoritative surveillance data** with ward identifiers and metric definitions
   (§2B). Without it, real polygons would carry synthetic values — a convincing map of nothing.
6. **Verify boundary compatibility** (§2C checklist) before any join.

Only after 1–4 may one ward be georeferenced and measured. Phase 5.6 (remaining wards) stays
out of scope until that single-ward result reports an acceptable, *measured* RMS.

**Do not substitute OSM, GADM, DataMeet, Google, citizen GPS, or old ward boundaries for
official NMC ward geometry at any step.**

---

## 8. Related records

- `dataset/gis/README.md` — GIS acquisition status (nothing acquired)
- `dataset/metadata/missing_data.md` — gaps 1, 3, 4
- `dataset/metadata/future_data_needed.md` — Priority 1 item 1, Priority 2 item 7
- `dataset/metadata/dataset_inventory.csv` / `licenses.csv` — `DS-036`, `DS-060`
- `DATASET.md`, `README.md` — provenance boundaries (authoritative ≠ synthetic demo ≠ citizen reports)
