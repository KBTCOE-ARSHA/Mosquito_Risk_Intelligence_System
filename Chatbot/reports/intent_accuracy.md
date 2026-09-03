# System Intent Classification Accuracy & Benchmark Report

**Date**: 2026-08-06
**Phase**: Phase 2.3.5 System Intent Layer
**Total Queries Tested**: 115
**Accuracy Score**: **100.00%** (115/115 Passed)
**Average Classification Latency**: **0.0436 ms**
**Max Classification Latency**: **1.3640 ms**

---

## Intent Category Breakdown

| Category | Expected Count | Correct | Accuracy (%) |
| --- | --- | --- | --- |
| `SYSTEM_INFO` | 45 | 45 | 100.00% |
| `DOMAIN_QUERY` | 35 | 35 | 100.00% |
| `STRUCTURED_QUERY` | 35 | 35 | 100.00% |

---

## System Query Pipeline Interception Verification (Zero Retrieval)

| Query | Route | Retrieval Latency | Chunks Used | Retrieval Performed | Verification Status |
| --- | --- | --- | --- | --- | --- |
| `What information do you have?` | `system` | `0.0 ms` | `0` | `False` | ✅ PASSED |
| `What can you do?` | `system` | `0.0 ms` | `0` | `False` | ✅ PASSED |
| `Help` | `system` | `0.0 ms` | `0` | `False` | ✅ PASSED |
| `Version` | `system` | `0.0 ms` | `0` | `False` | ✅ PASSED |
| `Which documents are available?` | `system` | `0.0 ms` | `0` | `False` | ✅ PASSED |

---

## Detailed Query Log (Sample)

| # | Query | Expected Intent | Predicted Intent | Status | Latency (ms) |
| --- | --- | --- | --- | --- | --- |
| 1 | What information do you have? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.785 |
| 2 | What can you do? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.017 |
| 3 | Help | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 4 | About | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 5 | Version | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 6 | Which documents are available? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.012 |
| 7 | Which diseases are covered? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 8 | Which mosquito species do you know? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.012 |
| 9 | What statistics can you provide? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 10 | What capabilities do you offer? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.020 |
| 11 | Supported questions | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 12 | Example questions | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 13 | User manual | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.028 |
| 14 | System version | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 15 | Current version | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 16 | Model info | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 17 | Available documents | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 18 | Documentation | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 19 | Repository | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 20 | Credits | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 21 | List features | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.041 |
| 22 | What features do you have? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.015 |
| 23 | What do you know? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 24 | Tell me system capabilities | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.014 |
| 25 | What documents do you contain? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.012 |
| 26 | What diseases do you cover? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 27 | What stats can you provide? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 28 | How to use? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 29 | Usage guide | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.013 |
| 30 | Help me | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 31 | Hi | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.008 |
| 32 | Hello | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.008 |
| 33 | Hey | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.008 |
| 34 | Menu | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.008 |
| 35 | Info | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.008 |
| 36 | Manual | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 37 | What topics do you cover? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 38 | List documents | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 1.364 |
| 39 | List diseases | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.026 |
| 40 | List species | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.015 |
| 41 | List statistics | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.015 |
| 42 | What papers do you have? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 43 | What guidelines do you contain? | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.011 |
| 44 | Sources list | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.009 |
| 45 | Knowledge sources | `SYSTEM_INFO` | `SYSTEM_INFO` | PASS | 0.010 |
| 46 | Explain dengue vector control. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.365 |
| 47 | What is the life cycle of Aedes aegypti? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.038 |
| 48 | How to calculate Breteau Index? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.010 |
| 49 | What is the recommended dosage for Temephos? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.019 |
| 50 | Describe symptoms of malaria. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.025 |
| 51 | What are WHO guidelines for thermal fogging? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.018 |
| 52 | How to identify mosquito breeding habitats? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.049 |
| 53 | What is biological control of larvae? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.029 |
| 54 | Explain insecticide resistance mechanisms. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.041 |
| 55 | What is the difference between Dengue and Chikungunya? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.013 |
| 56 | Recommended Indoor Residual Spraying (IRS) chemicals. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.040 |
| 57 | What is pupal survey methodology? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.028 |
| 58 | How does temperature affect Aedes albopictus breeding? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.032 |
| 59 | What is Pyriproxyfen larviciding protocol? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.039 |
| 60 | What is the incubation period for Zika virus? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.037 |
| 61 | Explain community participation in vector control. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.054 |
| 62 | What are standard operating procedures for larval surveillance? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.045 |
| 63 | How to store larvicides safely? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.043 |
| 64 | What are main symptoms of Chikungunya fever? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.019 |
| 65 | Why is container management important for Aedes control? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.055 |
| 66 | What is Bti larvicide? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.024 |
| 67 | What is Malathion fogging dosage? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.021 |
| 68 | How to conduct house survey for mosquito larvae? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.036 |
| 69 | What is the difference between Anopheles and Culex? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.020 |
| 70 | Explain vector competence. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.048 |
| 71 | What are non-chemical vector control methods? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.071 |
| 72 | How to manage insecticide resistance? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.062 |
| 73 | What is personal protection from mosquito bites? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.040 |
| 74 | What is dengue haemorrhagic fever? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.039 |
| 75 | How to eliminate standing water in urban areas? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.070 |
| 76 | What is Deltamethrin IRS protocol? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.044 |
| 77 | Explain biological larvicides like Bacillus thuringiensis israelensis. | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.049 |
| 78 | What are WHO space spraying recommendations? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.048 |
| 79 | How to conduct ovitrap monitoring? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.040 |
| 80 | What is vertical transmission of dengue virus in mosquitoes? | `DOMAIN_QUERY` | `DOMAIN_QUERY` | PASS | 0.046 |
| 81 | Total dengue cases in ward 5? | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.014 |
| 82 | Highest Breteau index in Panchavati zone? | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.025 |
| 83 | Hotspots this month. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.022 |
| 84 | Cases in Ward 12. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.016 |
| 85 | Malaria cases in Cidco. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.023 |
| 86 | Top 5 wards by house index. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.014 |
| 87 | Compare dengue cases between Nashik East and Nashik West. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.035 |
| 88 | Monthly trend of dengue cases in 2025. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.013 |
| 89 | Which ward had the lowest cases last month? | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.031 |
| 90 | Number of cases in Ward 16. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.011 |
| 91 | Surveillance survey results for Ward 21. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.013 |
| 92 | Total malaria cases in 2024. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.012 |
| 93 | Wards with high risk level in Satpur zone. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.031 |
| 94 | Breakdown of cases by ward in Nashik Road. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.030 |
| 95 | Total chikungunya cases this year. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.028 |
| 96 | Which ward has highest larval index? | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.029 |
| 97 | Compare malaria cases across all zones. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.027 |
| 98 | How many dengue cases reported in August 2025? | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.014 |
| 99 | Ward 7 dengue statistics. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.011 |
| 100 | Lowest Breteau index in Ward 3. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.012 |
| 101 | Show hotspots in Cidco zone. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.015 |
| 102 | Number of containers inspected in Ward 11. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.011 |
| 103 | Chikungunya cases in Ward 18. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.011 |
| 104 | Monthly dengue case count for 2026. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.049 |
| 105 | Ward 22 vector control metrics. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.013 |
| 106 | Top hotspots in Nashik West. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.016 |
| 107 | Total cases reported in July 2024. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.012 |
| 108 | Ward 15 container index. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.012 |
| 109 | High risk wards in Panchavati. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.028 |
| 110 | Compare house index between Ward 1 and Ward 2. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.014 |
| 111 | Total surveillance surveys conducted in 2025. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.017 |
| 112 | Dengue cases trend in Satpur. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.027 |
| 113 | Ward 28 malaria count. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.010 |
| 114 | Rank wards by dengue cases. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.026 |
| 115 | Cases in Ward 30. | `STRUCTURED_QUERY` | `STRUCTURED_QUERY` | PASS | 0.010 |