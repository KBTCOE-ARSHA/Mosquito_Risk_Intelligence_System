# Mosquito RAG Nashik Research Dataset

This directory contains research papers, bibliographies, and scripts to fetch open-access literature related to mosquito-borne diseases, epidemiology, and AI/ML implementations like RAG for healthcare, focusing heavily on Maharashtra.

## Contents
1. `PAPERS_CATALOG.md` - A complete curated list of 28 highly relevant research papers organized by category with summaries and DOIs/URLs.
2. `BIBLIOGRAPHY.bib` - BibTeX formatted citations for easy reference in academic or RAG settings.
3. `download_open_access.py` - A Python script utilizing the Unpaywall API and PubMed Central (PMC) OA API to automatically download PDFs for open-access papers.

## Paper Selection Methodology
The 28 papers selected represent a mix of:
- **Local Context**: Epidemiological and vector surveillance studies specific to Maharashtra (Nashik, Mumbai, Jalna, Ratnagiri) to ground the RAG application in the local reality.
- **National Trends**: Broader studies mapping malaria/dengue distribution across India.
- **Vector Control/Biology**: Essential studies on insecticide resistance and urban larval ecology.
- **Technology/AI**: Bleeding-edge research from 2025 detailing how Retrieval-Augmented Generation (RAG) is actively being used for healthcare chatbots and monitoring.

## How to use the download script
The `download_open_access.py` script attempts to programmatically locate the direct PDF links via Unpaywall (using DOIs) or PMC (using PMIDs), and downloads them using `curl.exe`.

### Prerequisites
- Python 3
- `requests` library (`pip install requests`)
- `curl.exe` installed on system (included by default on Windows 10/11)

### Running
```bash
cd d:\CLAUDE-WORKSPACE\ARSHA\mosquito-rag-nashik\dataset\research
python download_open_access.py
```

### Manual Downloads (If Script Fails)
Some publishers block automated scraping or curl requests even if the paper is open access. If the script fails, or if a paper is not open access:
1. Open the `PAPERS_CATALOG.md` file.
2. Follow the direct URL for each paper.
3. If it is behind a paywall, consider checking for a preprint on arXiv/bioRxiv or requesting via academic networks.
4. Download the PDF and place it in this `research/` directory.
