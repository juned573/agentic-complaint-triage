# Accuracy Report

- Model: `gemini-3.5-flash-lite`  |  Confidence threshold: `0.7`  |  Date: 2026-12-04
- Test set: 24 complaints (`tests/test_complaints_agri.csv`)

## Summary

| Metric | Result |
|---|---|
| Overall accuracy (all tests) | 24/24 (100.0%) |
| Exact category match (no extra or missing categories) | 22/24 (91.7%) |
| Accuracy on unseen tests (excluding task examples used in prompt) | 24/24 (100.0%) |
| Accuracy when auto-classified | 23/23 (100.0%) |
| Wrong auto-classifications (any message) | 0 |
| Real complaints sent to manual review | 0/23 |
| Vague complaints correctly sent to manual review | 1/1 |
| Reviewer agent triggered | 1/24 |
| Processing errors | 0 |

## Accuracy by group

| Group | Correct | Total | Accuracy |
|---|---|---|---|
| English | 6 | 6 | 100.0% |
| Hindi | 5 | 5 | 100.0% |
| Marathi | 5 | 5 | 100.0% |
| Mixed/Typos | 5 | 5 | 100.0% |
| Multi-category | 2 | 2 | 100.0% |
| Vague | 1 | 1 | 100.0% |

## Misclassified / failed cases

None - all test complaints were handled correctly.

## Over-tagged cases (correct primary, extra categories added)

| ID | Complaint | Expected | Predicted |
|---|---|---|---|
| 4 | I ordered 20 bags of fertilizer but was charged for 25. | Payment Issue | Payment Issue + Delivery Issue |
| 18 | Seeds ka payment UPI se kiya, paisa kat gaya par order confirm nahi hua | Payment Issue | Payment Issue + Delivery Issue |