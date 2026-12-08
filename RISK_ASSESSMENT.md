# AI Risk Assessment: Complaint Intelligence Platform

This is a self-assessment of the risks in this project and the controls in place for them.
It uses three references as a guide: the NIST AI Risk Management Framework (AI RMF 1.0),
the EU AI Act's risk tiers, and the principles of India's Digital Personal Data Protection
Act 2023 (DPDP Act). It is written for learning and review. It is not legal advice or a
formal compliance certification.

## 1. The system in one paragraph

Customers send complaints in English, Hindi, Marathi and other Indian languages, often
mixed. The system sends each complaint to the Google Gemini API, which returns a category,
language, sentiment, a short English summary and a confidence score. Code then checks the
answer. If confidence is below 0.7, the model reviews its own answer once more; if it is
still unsure, the complaint goes to a person for manual review. The reply shown to the
customer comes from fixed templates in `categories.yaml`, not from the model.

**Intended use:** sorting complaints so the right support team picks them up faster.
**Not intended for:** deciding refunds, compensation, or anything about the customer's
account. A person still handles every complaint after it is routed.

## 2. Risk level under the EU AI Act

The EU AI Act sorts AI systems into four levels: unacceptable (banned), high, limited and
minimal risk. High-risk uses are listed in the Act (for example credit scoring, hiring,
education, access to essential services, law enforcement).

Complaint routing is not on that list, so this system would most likely fall under
**minimal or limited risk**. The main obligation that could apply is **transparency**:
people should be told when AI is processing their message.

The company operates in India, so the EU AI Act would only apply directly if the system served
people in the EU. It is used here as a benchmark for good practice.

## 3. NIST AI RMF: how the project maps to the four functions

| Function | What it asks | What this project does |
|---|---|---|
| **Govern** | Who is responsible, and is the system documented? | README explains how it works, the model used, its limitations and how to change categories. Category rules live in one config file (`categories.yaml`). |
| **Map** | What is it used for, and what could go wrong? | Intended use is defined above. Main risks are listed in section 4. |
| **Measure** | Are the risks tested and measured? | 98-case test set across 7 languages plus mixed Hindi-English and Marathi-English, farm and general complaints, vague messages and non-complaints. Accuracy reported per group, with and without the examples used in the prompt. Each round of changes was re-tested and the reports kept in `tests/`. |
| **Manage** | Are there controls, and what happens when they fail? | Confidence threshold, agentic self-review, manual review for unclear complaints, validation of every model answer, fixed reply templates, retries when the API is down. |

## 4. Risk register

| # | Risk | Existing control | Remaining gap | Recommendation |
|---|---|---|---|---|
| 1 | **Wrong category** sends a complaint to the wrong team | Confidence threshold + self-review + manual review; 99% accuracy on the test set | Test set is small (98 cases) and written by me, so real complaints may be harder | Test on a larger set of real, anonymised complaints and report precision and recall per category |
| 2 | **Vague complaint gets guessed** instead of checked | Prompt tells the model to keep confidence low; code sends anything under 0.7 to a person (7/7 caught) | The threshold was set by hand | Tune the threshold on real data and track how many complaints go to manual review |
| 3 | **Model invents a category or returns bad output** | Structured JSON schema; code rejects unknown categories and clamps confidence to 0–1 | None significant | Keep the validation when changing models |
| 4 | **Weaker accuracy in some languages** (fairness) | Tested in English, Hindi, Marathi, mixed, and 4 other Indian languages | Only 4 test cases for the other regional languages combined | Add more cases per language and compare accuracy across them |
| 5 | **Model confidence is not reliable** | Code, not the model, makes the final routing decision | The confidence score is the model's own estimate and is not calibrated | Compare stated confidence against actual accuracy on real data |
| 6 | **Prompt injection** (a complaint that tries to instruct the model) | Output must match the schema and a valid category; the customer reply is a fixed template, so the model cannot write to the customer | A crafted message could still push a wrong category with high confidence | Add test cases with injection attempts; flag messages that contain instructions |
| 7 | **Personal data sent to a third party** | No complaint is stored by the app; API keys are kept in environment variables | Complaints may contain names, phone numbers or addresses, which are sent to Google's API as they are | Mask phone numbers and names before sending (see section 5) |
| 8 | **Vendor dependency** (Gemini outage or model change) | Retries with increasing waits; clear error message; model name set in one setting | A model update could change results without warning | Re-run `tests/evaluate.py` whenever the model changes |
| 9 | **No audit trail** of decisions | Each result includes `reasoning` and `reviewed_by_agent` | Results are not logged, so past decisions cannot be reviewed later | Log each decision (without personal data): time, category, confidence, status, model version |
| 10 | **Misuse of the public demo** | Batch limit of 20; 1,000-character limit on the web page | No login or rate limiting on the API | Add authentication and rate limiting before any real use |

## 5. Personal data under the DPDP Act 2023

The DPDP Act sets rules for handling personal data of people in India. The principles most
relevant here:

| Principle | What it means for this system | Status |
|---|---|---|
| **Notice and consent** | Customers should know their complaint is processed by AI and by a third-party service | Gap: no notice in the demo |
| **Purpose limitation** | Use complaint data only to route and resolve the complaint | Met: the app only classifies |
| **Data minimisation** | Send only what is needed | Gap: full text is sent, including any names or phone numbers |
| **Storage limitation** | Do not keep data longer than needed | Met in the app: it stores nothing. The API provider's retention also matters (below) |
| **Security safeguards** | Protect data and access | Partly met: keys in environment variables, HTTPS on Vercel; no login on the API |

**Third-party processing:** at the time of writing, Google's terms for the free tier of the
Gemini API allow Google to use submitted content to improve its products. Real customer
complaints should only be processed on a paid tier with suitable data terms, after checking
the current terms.

## 6. Next steps, in priority order

1. Mask phone numbers and names before calling the API (data minimisation).
2. Add a line to customer replies saying the complaint was sorted with the help of AI (transparency).
3. Log routing decisions without personal data (audit trail).
4. Add authentication and rate limiting to the API.
5. Test on real, anonymised complaints with per-language and per-category results.
