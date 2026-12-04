# Accuracy Report

- Model: `gemini-3.5-flash-lite`  |  Confidence threshold: `0.7`  |  Date: 2026-12-04
- Test set: 98 complaints (`tests/test_complaints_full.csv`)

## Summary

| Metric | Result |
|---|---|
| Overall accuracy (all tests) | 93/98 (94.9%) |
| Exact category match (no extra or missing categories) | 92/98 (93.9%) |
| Accuracy on unseen tests (excluding task examples used in prompt) | 88/93 (94.6%) |
| Accuracy when auto-classified | 70/73 (95.9%) |
| Wrong auto-classifications (any message) | 3 |
| Real complaints sent to manual review | 0/75 |
| Vague complaints correctly sent to manual review | 7/7 |
| Reviewer agent triggered | 8/98 |
| Processing errors | 0 |

## Accuracy by group

| Group | Correct | Total | Accuracy |
|---|---|---|---|
| Generic - English | 9 | 10 | 90.0% |
| Generic - Hindi | 8 | 8 | 100.0% |
| Generic - Marathi | 8 | 8 | 100.0% |
| Generic - Mixed Hindi-English | 5 | 6 | 83.3% |
| Generic - Mixed Marathi-English | 5 | 5 | 100.0% |
| Generic - Typos/Informal | 3 | 4 | 75.0% |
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
| Greeting + problem | 3 | 4 | 75.0% |
| Vague | 3 | 3 | 100.0% |

## Misclassified / failed cases

| ID | Group | Complaint | Expected | Predicted | Confidence |
|---|---|---|---|---|---|
| 10 | Generic - English | How do I change the email address on my account? | Other | Not a Complaint | 0.95 |
| 28 | Generic - Mixed Hindi-English | Mera TV on hi nahi ho raha, screen black hai | Device Issue | Other | 0.95 |
| 38 | Generic - Typos/Informal | prodct not wrking sinse yesterdy plz help | Product Issue | Device Issue | 0.9 |
| 48 | Generic - Multi-category | टेक्नीशियन ने इंस्टॉलेशन के ₹500 एक्स्ट्रा चार्ज किए | Installation Issue + Payment Issue | Installation Issue | 0.9 |
| 95 | Greeting + problem | Hi, how do I change the email on my account? | Other | Not a Complaint | 1.0 |

## Over-tagged cases (correct primary, extra categories added)

| ID | Complaint | Expected | Predicted |
|---|---|---|---|
| 55 | I ordered 20 bags of fertilizer but was charged for 25. | Payment Issue | Payment Issue + Delivery Issue |