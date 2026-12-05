# Accuracy Report

- Model: `gemini-3.5-flash-lite`  |  Confidence threshold: `0.7`  |  Date: 2026-12-05
- Test set: 98 complaints (`tests/test_complaints_full.csv`)

## Summary

| Metric | Result |
|---|---|
| Overall accuracy (all tests) | 97/98 (99.0%) |
| Exact category match (no extra or missing categories) | 96/98 (98.0%) |
| Accuracy on unseen tests (excluding task examples used in prompt) | 92/93 (98.9%) |
| Accuracy when auto-classified | 74/75 (98.7%) |
| Wrong auto-classifications (any message) | 1 |
| Real complaints sent to manual review | 0/75 |
| Vague complaints correctly sent to manual review | 7/7 |
| Reviewer agent triggered | 7/98 |
| Processing errors | 0 |

## Accuracy by group

| Group | Correct | Total | Accuracy |
|---|---|---|---|
| Generic - English | 10 | 10 | 100.0% |
| Generic - Hindi | 8 | 8 | 100.0% |
| Generic - Marathi | 8 | 8 | 100.0% |
| Generic - Mixed Hindi-English | 6 | 6 | 100.0% |
| Generic - Mixed Marathi-English | 5 | 5 | 100.0% |
| Generic - Typos/Informal | 4 | 4 | 100.0% |
| Generic - Other regional | 4 | 4 | 100.0% |
| Generic - Multi-category | 2 | 3 | 66.7% |
| Generic - Vague | 3 | 3 | 100.0% |
| Agri - English | 6 | 6 | 100.0% |
| Agri - Hindi | 5 | 5 | 100.0% |
| Agri - Marathi | 5 | 5 | 100.0% |
| Agri - Mixed/Typos | 5 | 5 | 100.0% |
| Agri - Multi-category | 2 | 2 | 100.0% |
| Agri - Vague | 1 | 1 | 100.0% |
| Not a complaint | 16 | 16 | 100.0% |
| Greeting + problem | 4 | 4 | 100.0% |
| Vague | 3 | 3 | 100.0% |

## Misclassified / failed cases

| ID | Group | Complaint | Expected | Predicted | Confidence |
|---|---|---|---|---|---|
| 48 | Generic - Multi-category | टेक्नीशियन ने इंस्टॉलेशन के ₹500 एक्स्ट्रा चार्ज किए | Installation Issue + Payment Issue | Installation Issue | 0.95 |

## Over-tagged cases (correct primary, extra categories added)

| ID | Complaint | Expected | Predicted |
|---|---|---|---|
| 57 | The agronomist promised to visit my farm but nobody came and the helpline does not answer. | Service Issue | Service Issue + Installation Issue |