# Robustness Validation Report

**Date**: 2026-08-06 04:47:42 UTC

## Summary

- Total edge cases tested: 23
- Crashes: 0
- Verdict: ✅ PASS

## Edge Case Results

| Category | Input | Crashed | Route | Error |
|---|---|---|---|---|
| Empty input | `''` | ✅ No | rag | - |
| Whitespace only | `'   '` | ✅ No | rag | - |
| None input | `None` | ✅ No | rag | - |
| Single character | `'?'` | ✅ No | rag | - |
| Extremely long input | `'What are the dengue cases Wha` | ✅ No | structured | - |
| Typos | `'dengu cases in nashk ward 5'` | ✅ No | structured | - |
| More typos | `'mosquto breading sites in cid` | ✅ No | rag | - |
| Hindi-English mix | `'Ward 5 mein kitne dengue case` | ✅ No | structured | - |
| Hindi query | `'Dengue ke cases kitne hain wa` | ✅ No | structured | - |
| Multiple questions | `'What is dengue? How many case` | ✅ No | structured | - |
| Contradictory | `'Show me wards with zero dengu` | ✅ No | structured | - |
| Out-of-domain | `'Recipe for making biryani at ` | ✅ No | rag | - |
| Another OOD | `"What is the score of today's ` | ✅ No | rag | - |
| Unknown ward | `'Cases in Ward 99'` | ✅ No | structured | - |
| Unknown ward name | `'Dengue cases in Gandhinagar w` | ✅ No | structured | - |
| Unknown species | `'What is the habitat of Aedes ` | ✅ No | rag | - |
| Future dates | `'Dengue cases in December 2030` | ✅ No | structured | - |
| Past dates | `'Malaria cases in Nashik in 18` | ✅ No | structured | - |
| Malformed query | `'??!@#$%^&*()'` | ✅ No | rag | - |
| SQL injection attempt | `"'; DROP TABLE hotspots; --"` | ✅ No | structured | - |
| Missing context | `'What about that thing we disc` | ✅ No | rag | - |
| Just numbers | `'12345'` | ✅ No | rag | - |
| Mixed scripts | `'डेंगू cases कितने हैं Ward 5 ` | ✅ No | structured | - |
