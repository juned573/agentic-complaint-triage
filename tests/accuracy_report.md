# Accuracy Report

- Model: `gemini-3.5-flash-lite`  |  Confidence threshold: `0.7`  |  Date: 2026-12-04
- Test set: 54 complaints (`tests/test_complaints.csv`)

## Summary

| Metric | Result |
|---|---|
| Overall accuracy (all tests) | 50/54 (92.6%) |
| Exact category match (no extra or missing categories) | 49/54 (90.7%) |
| Accuracy on unseen tests (excluding task examples used in prompt) | 45/49 (91.8%) |
| Accuracy when auto-classified | 45/45 (100.0%) |
| Wrong auto-classifications (any message) | 1 |
| Real complaints sent to manual review | 0/47 |
| Vague complaints correctly sent to manual review | 2/3 |
| Reviewer agent triggered | 2/54 |
| Processing errors | 3 |

## Accuracy by group

| Group | Correct | Total | Accuracy |
|---|---|---|---|
| English | 8 | 10 | 80.0% |
| Hindi | 8 | 8 | 100.0% |
| Marathi | 8 | 8 | 100.0% |
| Mixed Hindi-English | 5 | 6 | 83.3% |
| Mixed Marathi-English | 5 | 5 | 100.0% |
| Typos/Informal | 4 | 4 | 100.0% |
| Other regional | 4 | 4 | 100.0% |
| Multi-category | 3 | 3 | 100.0% |
| Vague | 2 | 3 | 66.7% |
| Not a complaint | 3 | 3 | 100.0% |

## Misclassified / failed cases

| ID | Group | Complaint | Expected | Predicted | Confidence |
|---|---|---|---|---|---|
| 5 | English | I received a blue shirt instead of the black one I ordered. | Delivery Issue | ERROR: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |  |
| 10 | English | How do I change the email address on my account? | Not a Complaint | Other | 0.95 |
| 32 | Mixed Hindi-English | Product ka packing phata hua tha aur item andar se damaged tha | Product Issue | ERROR: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |  |
| 51 | Vague | It's not right, fix it. | Needs Manual Review | ERROR: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}} |  |

## Over-tagged cases (correct primary, extra categories added)

| ID | Complaint | Expected | Predicted |
|---|---|---|---|
| 22 | पैसे कापले गेले पण ऑर्डर कन्फर्म झाली नाही. | Payment Issue | Payment Issue + Delivery Issue |