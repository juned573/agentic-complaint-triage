# Multilingual Complaint Classifier

This project classifies customer complaints into categories like Delivery Issue or
Payment Issue. Complaints can be written in English, Hindi, Marathi, other Indian
languages, or a mix of them (for example Hinglish). For every complaint it returns the
detected language, the category, a short summary of the problem, a confidence score and
the sentiment. If it isn't confident enough, the complaint is marked for manual review
instead of being forced into a category.

Built with Python, FastAPI and the Google Gemini API.

## How it works

The classification is done by an LLM (Gemini) rather than a trained model or keyword
matching. Complaints come in several languages and scripts, often mixed, with spelling
mistakes and informal wording. Keyword rules break on these quickly, and training a
model would need a large labelled multilingual dataset, which I didn't have.

The flow for one complaint:

```
POST /classify
  -> build the prompt from categories.yaml
  -> Gemini returns JSON (category, language, summary, confidence, sentiment)
  -> validate the response in code
  -> if confidence < 0.7 or the category is invalid, ask Gemini to review it again
  -> if it is still below 0.7, set status to needs_manual_review
  -> return the result
```

Some details:

- The prompt is generated from `categories.yaml`. Each category has a description and
  a few example complaints in different languages, and there are rules for categories
  that are easy to mix up (Device vs Product, Installation vs Service, Payment vs
  Delivery).
- Gemini is called with a JSON schema (Pydantic models in `app/schemas.py`), so the
  response always has the same fields. Temperature is set to 0 so the same complaint
  gets the same answer.
- The response is checked in code before it is used. The category has to exist in the
  config, confidence is kept between 0 and 1, and invalid or duplicate secondary
  categories are removed.
- Whether a complaint is auto-classified or sent to manual review is decided in code
  using the threshold, not by the model. The model's best guess is still kept in the
  `reasoning` field so the person reviewing it has a starting point.
- The second review only runs for unclear complaints. In my test run it ran for 3 out
  of 51.
- A complaint can have more than one category. `primary_category` is the main one and
  `secondary_categories` lists the others, but only when the customer describes a
  separate second problem (e.g. money debited and order not delivered).
- `issue_summary` is always in English so anyone on the support side can read it.

## Model

I'm using `gemini-3.5-flash-lite`. I started with `gemini-3.5-flash` but hit the free
tier limit while running the evaluation, so I switched. The model name is read from
`.env`, so changing it is a one line change.

I went with Gemini because it handles Hindi and Marathi well, supports structured JSON
output and has a free tier. Claude or GPT would also work but need a paid key. I didn't
go with smaller open models (Llama through Groq, or running one locally) because they
are generally weaker on Marathi.

## Categories

Categories are defined in `categories.yaml`:

- Product Issue
- Delivery Issue
- Installation Issue
- Payment Issue
- Service Issue
- Device Issue
- Other

To add or change a category, edit the YAML file and restart the server. No code needs
to change, since the prompt, the validation and the `/categories` endpoint all read
from this file.

## API

Start the server and open http://127.0.0.1:8000/docs to try the endpoints in the
browser.

| Method | Endpoint | Description |
|---|---|---|
| GET | /health | Status, model name and threshold |
| GET | /categories | Configured categories |
| POST | /classify | Classify one complaint |
| POST | /classify/batch | Classify up to 20 complaints |

Example request to `/classify`:

```json
{ "text": "माझं डिव्हाइस चालू होत नाहीये." }
```

Example response:

```json
{
  "complaint_text": "माझं डिव्हाइस चालू होत नाहीये.",
  "detected_language": "Marathi",
  "is_mixed_language": false,
  "primary_category": "Device Issue",
  "secondary_categories": [],
  "issue_summary": "The customer's device is not turning on.",
  "confidence": 0.95,
  "sentiment": "Negative",
  "status": "auto_classified",
  "reviewed_by_agent": false,
  "reasoning": "The device will not power on, which is a device functioning problem."
}
```

When a complaint is unclear, the response has `"primary_category": "Needs Manual Review"`
and `"status": "needs_manual_review"`.

In the batch endpoint, if one complaint fails the others are still returned, and the
failed ones are listed under `failures`.

Errors: 400 if a batch has more than 20 complaints, 422 for empty or invalid input,
503 if the Gemini call fails.

## Setup

You need Python 3.10 or newer (I used 3.14) and a Gemini API key from Google AI Studio.

```
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Add your API key to `.env`, then start the server:

```
py -m uvicorn app.main:app --reload
```

I'm using `py -m uvicorn` instead of just `uvicorn` because Windows Smart App Control
blocked `uvicorn.exe` on my machine.

## Testing and accuracy

`tests/test_complaints.csv` has 51 complaints, each with the expected category. They
cover:

- English, Hindi and Marathi
- mixed Hindi + English and Marathi + English
- spelling mistakes and informal text
- Tamil, Gujarati, Bengali and Telugu
- complaints that belong to two categories
- vague complaints that should go to manual review

To run the evaluation:

```
py -X utf8 tests\evaluate.py
```

It saves every prediction to `tests/results.csv` and a summary to
`tests/accuracy_report.md`. There's a 5 second pause between complaints to stay within
the free tier rate limit, so a full run takes around 7 minutes.

Results with `gemini-3.5-flash-lite` and a threshold of 0.7:

| Metric | Result |
|---|---|
| Overall accuracy | 51/51 |
| Accuracy without the 5 task examples | 46/46 |
| Exact category match | 49/51 |
| Wrong auto-classifications | 0 |
| Vague complaints sent to manual review | 3/3 |
| Second review used | 3/51 |

All groups (English, Hindi, Marathi, mixed, typos, other languages, multi-category and
vague) got every case right. The per-group breakdown is in `tests/accuracy_report.md`.

A few notes on these numbers:

The 5 example complaints from the task statement are also used as examples in
`categories.yaml`, so the model has effectively seen them. That's why I also report
accuracy without them.

Overall accuracy only checks that the expected categories are present. My first run
was also 51/51, but when I added an exact match check I found 4 complaints had an extra
secondary category that wasn't really a separate problem (for example a phone that won't
charge tagged as both Device and Product). I changed the prompt so a secondary category
is only added for a separate second problem, which brought it down to 2. The remaining
two (IDs 30 and 31) are borderline, and I left them instead of tuning the prompt further
to fit this test set. The report from before this change is in
`tests/accuracy_report_v1_baseline.md`.

The test set is small and I wrote it myself, so the complaints are cleaner than real
ones would be. I'd treat these results as a good sanity check, not as proof of how it
would do in production.

## Project structure

```
app/
  main.py           FastAPI endpoints
  classifier.py     prompt, Gemini call, validation and review step
  schemas.py        Pydantic models for input and output
tests/
  test_complaints.csv
  evaluate.py
  accuracy_report.md
  accuracy_report_v1_baseline.md
  results.csv
categories.yaml
.env.example
requirements.txt
```

## Limitations

- It needs internet access and a working Gemini key, and each complaint takes one or
  two API calls, so speed depends on Gemini's response time.
- The confidence score comes from the model itself, so the 0.7 threshold may need
  adjusting on real data.
- Borderline complaints can still get an extra secondary category.
- The free tier limits how many complaints can be processed per day.

## What I'd add next

- Map each category to the team that handles it and send the result to a ticketing or
  CRM system.
- Suggest a resolution for each complaint based on the company's own SOPs and knowledge
  base (retrieval based), so suggestions follow actual policy instead of being made up
  by the model.
- Use corrections from manual review as new test cases and examples.
- Test on a larger set of real, anonymised complaints and report precision and recall
  per category.
- Add authentication and rate limiting to the API.
