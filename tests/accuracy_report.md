# Accuracy Report

- Model: `gemini-3.5-flash-lite`  |  Confidence threshold: `0.7`  |  Date: 2026-12-04
- Test set: 51 complaints (`tests/test_complaints.csv`)

## Summary

| Metric | Result |
|---|---|
| Overall accuracy (all tests) | 51/51 (100.0%) |
| Exact category match (no extra or missing categories) | 49/51 (96.1%) |
| Accuracy on unseen tests (excluding task examples used in prompt) | 46/46 (100.0%) |
| Accuracy when auto-classified | 48/48 (100.0%) |
| Wrong auto-classifications | 0 |
| Real complaints sent to manual review | 0/48 |
| Vague complaints correctly sent to manual review | 3/3 |
| Reviewer agent triggered | 3/51 |
| Processing errors | 0 |

## Accuracy by group

| Group | Correct | Total | Accuracy |
|---|---|---|---|
| English | 10 | 10 | 100.0% |
| Hindi | 8 | 8 | 100.0% |
| Marathi | 8 | 8 | 100.0% |
| Mixed Hindi-English | 6 | 6 | 100.0% |
| Mixed Marathi-English | 5 | 5 | 100.0% |
| Typos/Informal | 4 | 4 | 100.0% |
| Other regional | 4 | 4 | 100.0% |
| Multi-category | 3 | 3 | 100.0% |
| Vague | 3 | 3 | 100.0% |

## Over-tagged cases (correct primary, extra categories added)

| ID | Complaint | Expected | Predicted |
|---|---|---|---|
| 30 | Refund kab aayega? 15 din se wait kar raha hoon | Payment Issue | Payment Issue + Service Issue |
| 31 | मेरा order cancel हो गया पर paise वापस नहीं आए | Payment Issue | Payment Issue + Delivery Issue |

## Misclassified / failed cases

None - all test complaints were handled correctly.