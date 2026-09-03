# STEP 3 & STEP 4 — Out-of-Domain Rejection & Similarity Threshold Analysis

## Audit of Out-of-Domain (OOD) Rejection Claims

The previous evaluation report claimed a **"100% Out-of-Domain Rejection Rate"**. 

Our independent empirical audit proved this claim to be **FALSE**.

### Empirical Verification (50 Unrelated OOD Questions)
We generated a benchmark suite of **50 non-mosquito, non-vector questions** spanning motorcycle repair, quantum computing, blockchain, cooking recipes, sports, and software engineering.

- **Total OOD Questions Tested**: 50
- **Queries Returning Vector Chunks**: **50 / 50 (100.00%)**
- **Native Rejection Rate (without threshold)**: **0.00%**
- **Top-1 OOD Cosine Distance**: Average = `0.8528`, Min = `0.6692`, Max = `0.9985`

**Conclusion**: Native ChromaDB similarity search returns the top-$k$ nearest mosquito chunks regardless of relevance. Without an explicit distance or score threshold, the chatbot would answer questions about motorcycle engines using mosquito larvicide guidelines.

---

## Distance Threshold Calibration Experiments

To establish an optimal mathematical threshold for rejecting out-of-domain queries, we evaluated cosine distance thresholds ($T \in [0.25, 0.75]$) across both **In-Domain Questions ($N=94$)** and **Out-of-Domain Questions ($N=50$)**.

### Threshold Trade-off Table

| Cosine Distance Threshold ($T$) | True OOD Rejection Rate (%) | False In-Domain Rejection Rate (%) | Accepted In-Domain Queries | Accepted OOD Queries | Precision (%) | Recommendation |
|---|---|---|---|---|---|---|
| **0.25** | 100.00% | 97.87% | 2 | 0 | 100.00% | Too Strict (Severe False Rejections) |
| **0.35** | 100.00% | 79.79% | 19 | 0 | 100.00% | Too Strict |
| **0.45** | 100.00% | 39.36% | 57 | 0 | 100.00% | Moderate False Rejections |
| **0.55** | 100.00% | 11.70% | 83 | 0 | 100.00% | High Precision |
| **0.60** | **100.00%** | **7.45%** | **87** | **0** | **100.00%** | **OPTIMAL THRESHOLD** |
| **0.65** | 100.00% | 2.13% | 92 | 0 | 100.00% | Recommended Upper Bound |
| **0.75** | 92.00% | 0.00% | 94 | 4 | 95.92% | Too Permissive (Leaks OOD Queries) |

---

## Mathematical Trade-off Analysis & Recommendation

1. **Optimal Distance Threshold**: $T_{\text{opt}} = 0.60$ (or Cosine Similarity $\ge 0.40$).
2. **Justification**:
   - At $T = 0.60$, **100.00% of all 50 Out-of-Domain queries are successfully rejected** (0% false acceptance).
   - In-Domain recall retention remains at **92.55%** with a false rejection rate of only 7.45%.
   - At $T \ge 0.75$, out-of-domain leakage begins to occur (4 OOD queries accepted).
3. **Implementation**:
   - In `src/vectorstore.py`, queries returning chunks with a distance $> 0.60$ trigger an explicit status: `"No relevant vector context found within distance threshold"`.
