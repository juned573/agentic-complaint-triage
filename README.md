# Agentic Complaint Triage

**Live demo:** https://agentic-complaint-triage-ijlp.vercel.app/
(API documentation: https://agentic-complaint-triage-ijlp.vercel.app/docs)

An LLM agent, built with LangGraph, that triages customer complaints into categories
like Delivery Issue or Payment Issue, and an MCP server that lets other AI assistants and
agents use it as a tool. Complaints can be written in English, Hindi, Marathi, other Indian
languages, or a mix of them (for example Hinglish). For every complaint it returns the
detected language, the category, a short summary of the problem, a confidence score,
the sentiment and a reply message for the customer.

It is set up for an agritech company that sells seeds, fertilizers, pesticides,
irrigation equipment and farm devices to farmers, and also sells general products to
other customers, so it handles both farm-related and general complaints. The company
description lives in `categories.yaml`, so it can be adapted to any other business.

Messages that are not complaints (a greeting, just a name, "thank you", a question
about office timings) get a reply asking the customer how we can help. Complaints that
are too vague to classify are sent to a person for manual review instead of being
forced into a category.

There is a simple web page for trying it out, a REST API for connecting it to other
systems, and an MCP server for AI agents. Built with Python, LangGraph, LangChain, the
MCP Python SDK, FastAPI, Jinja2 and the Google Gemini API.

This repository grew out of my earlier multilingual complaint classifier and focuses on
the agent side: the LangGraph workflow, guardrails, evaluation, tests and CI, logging and
the MCP tool interface.

## How it works

The classification is done by an LLM (Gemini) rather than a trained model or keyword
matching. Complaints come in several languages and scripts, often mixed, with spelling
mistakes and informal wording. Keyword rules break on these quickly, and training a
model would need a large labelled multilingual dataset, which I didn't have.

### The agent workflow (LangGraph)

The workflow is a LangGraph graph, defined in `app/graph.py`. Every complaint runs
through it:

```mermaid
graph TD;
    start([start]) --> classify;
    classify -. not a complaint .-> not_a_complaint;
    classify -. unsure or invalid category .-> review;
    classify -. confident .-> decide;
    review --> decide;
    not_a_complaint --> finish([end]);
    decide --> finish;
```

| Step | What it does |
|---|---|
| `classify` | Sends the complaint to Gemini and checks the answer in code |
| branch after `classify` | Picks the next step: greeting or general question, unsure or invalid answer, or confident answer |
| `review` | Asks Gemini to look again, with its first answer in front of it |
| `decide` | Applies the 0.7 threshold: auto-classified, or manual review |
| `not_a_complaint` | Prepares the "how can we help" reply |

The steps share a state (the complaint, the first and final answers, whether the
review ran, and the number of Gemini calls). The dotted lines are the conditional edge:
the branch is chosen in code by `route_after_classify`, not by the model. The two steps
that call Gemini have a LangGraph `RetryPolicy`. Gemini itself is called through
LangChain (`langchain-google-genai`) with structured output, so every answer matches
the Pydantic schema.

In short, for one message:

```
classify -> not a complaint?           -> status = not_a_complaint
         -> unsure or invalid category -> review -> decide
         -> confident                  -> decide
decide   -> confidence >= 0.7 and valid -> status = auto_classified
         -> otherwise                   -> status = needs_manual_review
```

Some details:

- The prompt is generated from `categories.yaml`: a short description of the company,
  a description and example complaints for each category, and rules for categories
  that are easy to mix up (Device vs Product, Product vs Delivery, Installation vs
  Service, Payment vs Delivery).
- Gemini is called through LangChain with structured output (Pydantic models in
  `app/schemas.py`), so the response always has the same fields. Temperature is set to
  0 so the same message gets the same answer.
- The response is checked in code before it is used. The category has to exist in the
  config, confidence is kept between 0 and 1, and invalid or duplicate secondary
  categories are removed.
- Whether a complaint is auto-classified or sent to manual review is decided in code
  using the threshold, not by the model. The model's best guess is still kept in the
  `reasoning` field so the person reviewing it has a starting point.
- The second review works like a small agent loop: the system classifies the message,
  checks its own answer, and if it isn't sure it looks at the complaint again with its
  first answer in front of it before deciding. The `reviewed_by_agent` field shows when
  this happened. It only runs for unclear complaints, so most messages need a single
  API call, and messages that are not complaints skip it completely.
- If Gemini is busy or briefly unavailable, the LangGraph `RetryPolicy` runs the step
  again, up to four attempts in total, with the wait doubling each time (3, 6 and 12
  seconds). LangChain's own retries are switched off so nothing is retried twice.
- A complaint can have more than one category. `primary_category` is the main one and
  `secondary_categories` lists the others, but only when the customer describes a
  separate second problem (e.g. money debited and seeds not delivered).
- `issue_summary` is always in English so anyone on the support side can read it.

### How messages are classified

| Message | Example | Result |
|---|---|---|
| Product not working, damaged, defective or performing poorly | "बियाणे उगवलेच नाहीत" (the seeds did not germinate) | Product Issue |
| Not delivered, delayed or wrong item delivered | "खताची ऑर्डर अजून मिळाली नाही" (fertilizer order not received yet) | Delivery Issue |
| Installation pending or failed, technician problems | "Technician has not come to install the solar water pump yet." | Installation Issue |
| Payment failure, refund pending, incorrect bill | "Seeds ka payment UPI se kiya, paisa kat gaya par order confirm nahi hua" | Payment Issue |
| Poor service, unresolved issue, support delays | "हेल्पलाईनवर फोन केला तर कोणी उचलत नाही" (nobody answers the helpline) | Service Issue |
| Device malfunction, connectivity or hardware problem | "बैटरी वाला स्प्रेयर चार्ज नहीं हो रहा" (battery sprayer is not charging) | Device Issue |
| A complaint or request that fits none of the above | "I can't log in to my account." | Other |
| Two separate problems in one message | "पैसे कट गए लेकिन बीज की डिलीवरी नहीं हुई" (money deducted but seeds not delivered) | Payment Issue + Delivery Issue |
| Greeting or name followed by a problem | "Hello, my pump motor is not starting" | The problem's category (Device Issue) |
| Unhappy, but no problem stated | "Very disappointed with your company." | Needs Manual Review |
| Greeting, thanks, "ok", a test message | "hello", "धन्यवाद" | Not a Complaint |
| Only a name or phone number | "Ramesh Patil" | Not a Complaint |
| General question about the company | "What is your customer care email?" | Not a Complaint |

The first seven rows are the categories required by the task. Needs Manual Review and
Not a Complaint are statuses, not categories, so the category list itself is unchanged.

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

The same file also holds the company description used in the prompt, the rules for
similar categories, and the reply messages sent back for each outcome. To add or
change a category, or to adapt the system to a different company, edit the YAML file
and restart the server. No code needs to change.

The categories are the ones from the task, described in both general and farm terms.
For example Device Issue covers phones and TVs as well as pump motors, battery sprayers
and soil sensors, and Product Issue covers seeds that did not germinate and fertilizer
that did not work.

## Web page and API

The web page (`app/templates/index.html`) is filled in by FastAPI on the server, so it
needs no JavaScript. It has a short description of the project, example buttons, a text
box, the result with the reply to the customer, and a details table with every field
the API returns. Both the page and the API use the same classifier.

| Method | Endpoint | Description |
|---|---|---|
| GET / POST | / | Web page for trying the classifier |
| GET | /docs | Interactive API documentation |
| GET | /health | Status, model name and threshold |
| GET | /categories | Configured categories |
| POST | /classify | Classify one message |
| POST | /classify/batch | Classify up to 20 messages |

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
  "reasoning": "The device will not power on, which is a device functioning problem.",
  "message": "Thank you. Your complaint has been registered as a Device Issue. Our team will look into it."
}
```

`status` is one of:

- `auto_classified` - the category was assigned automatically
- `needs_manual_review` - unclear complaint, `primary_category` is "Needs Manual Review"
- `not_a_complaint` - greeting or general question, `primary_category` is "Not a Complaint"

`message` is the text the calling app can show to the customer. The wording for each
status comes from `categories.yaml`.

In the batch endpoint, if one message fails the others are still returned, and the
failed ones are listed under `failures`.

Errors: 400 if a batch has more than 20 messages, 422 for empty or invalid input,
503 if the Gemini call fails. The web page shows a short message instead (for example
"Please type a complaint first"), and complaints on the page are limited to 1000
characters.

## MCP server (the agent as a tool for other AI agents)

`app/mcp_server.py` exposes the triage agent through the Model Context Protocol (MCP),
the standard way for AI applications such as Claude Desktop, IDE assistants or other
agents to discover and call tools. It runs the same LangGraph workflow as the web page and
the REST API, so every interface gives the same answer.

| Tool | Input | Returns |
|---|---|---|
| `classify_complaint` | `text` | category, status, confidence, language, sentiment, English summary, reply to the customer, and what the status means |
| `classify_batch` | `texts` (up to 20) | one result per complaint, in order; a failed complaint has an `error` field and does not stop the others |
| `list_categories` | nothing | the categories with descriptions, the confidence threshold, and what each status means |

Design choices:

- The server's instructions and the tool descriptions tell the calling agent that
  `needs_manual_review` means a person must check the complaint, so another agent does
  not act on an uncertain category automatically.
- Expected problems (empty text, text over 1,000 characters, the model service
  unavailable) come back as a readable `error` field instead of an exception, so the
  calling agent can understand what went wrong and decide what to do.
- Each tool call gets its own request ID in the logs, and the complaint text is never
  logged.

Run the server (MCP clients start it themselves over standard input/output):

```
pip install -r requirements-dev.txt
python -m app.mcp_server
```

`scripts/mcp_demo.py` does what an AI assistant does: it starts the server, lists its
tools and calls them over MCP.

```
python scripts/mcp_demo.py
```

```
Tools offered by the server:
  - classify_complaint: Classify one customer complaint (English, Hindi, Marathi or mixed). ...
  - classify_batch: Classify up to 20 customer complaints in one call. ...
  - list_categories: List the complaint categories this agent uses, ...

Complaint: माझं डिव्हाइस चालू होत नाहीये.
  category: Device Issue  |  status: auto_classified  |  confidence: 0.95  |  language: Marathi

Complaint: Seeds ka payment UPI se kiya, paisa kat gaya par order confirm nahi hua
  category: Payment Issue  |  status: auto_classified  |  confidence: 0.95  |  language: Hinglish

Complaint: hello
  category: Not a Complaint  |  status: not_a_complaint  |  confidence: 1.0  |  language: English
```

During that run Gemini answered one call with "503 UNAVAILABLE" (high demand); the
LangGraph retry policy repeated the step and the demo completed normally.

**Using it from Claude Desktop:** add the server to Claude Desktop's configuration file
(Settings > Developer > Edit Config, `claude_desktop_config.json`), using the full paths
on your machine, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "complaint-triage": {
      "command": "J:\\agentic-complaint-triage\\.venv\\Scripts\\python.exe",
      "args": ["J:\\agentic-complaint-triage\\app\\mcp_server.py"]
    }
  }
}
```

Claude can then call the tools, for example when asked "Classify these three customer
complaints and tell me which ones need a person to review them." The server reads the
Gemini key from the project's `.env` file, so the key never goes into the Claude
configuration.

## Running it on your own machine

You need Python 3.10 or newer (I used 3.14 on Windows) and your own Gemini API key.
The key is not included in this repository.

**1. Get the code**

```
git clone https://github.com/juned573/agentic-complaint-triage.git
cd agentic-complaint-triage
```

Or use Code > Download ZIP on GitHub, unzip it and open a terminal in that folder.

**2. Get a Gemini API key**

Go to https://aistudio.google.com, sign in with a Google account, click "Get API key"
and then "Create API key". The free tier is enough to run this project.

**3. Create a virtual environment and install the libraries**

Windows (PowerShell):

```
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Mac / Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If PowerShell says running scripts is disabled, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and activate again.

**4. Add your API key**

Copy the example settings file (`copy .env.example .env` on Windows,
`cp .env.example .env` on Mac/Linux), open `.env` and replace
`your-gemini-api-key-here` with your key:

```
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
CONFIDENCE_THRESHOLD=0.7
LOG_LEVEL=INFO
```

**5. Start the server**

```
py -m uvicorn app.main:app --reload          (Windows)
python -m uvicorn app.main:app --reload      (Mac / Linux)
```

Open http://127.0.0.1:8000 for the web page, or http://127.0.0.1:8000/docs to try the
API directly (choose POST /classify, click "Try it out", enter
`{"text": "मेरा प्रोडक्ट अभी तक डिलीवर नहीं हुआ।"}` and click "Execute"). If port 8000 is
already in use, add `--port 8002` and use that port instead.

I'm using `py -m uvicorn` instead of just `uvicorn` because Windows Smart App Control
blocked `uvicorn.exe` on my machine.

**6. Run the tests (optional)**

```
py -X utf8 tests\evaluate.py tests\test_complaints_full.csv          (Windows)
python -X utf8 tests/evaluate.py tests/test_complaints_full.csv      (Mac / Linux)
```

This takes around 12 to 14 minutes because of a pause between calls for the free tier
rate limit. The results are written to `tests/accuracy_report_full.md` and
`tests/results_full.csv`.

**Common problems**

- `404 ... model not found` or "no longer available": the model name in `.env` isn't
  available to your key. Pick a current Flash model from the model list in AI Studio
  and put its name in `GEMINI_MODEL`.
- `429` or "exceeded your current quota": free tier limit reached. Wait a minute, or
  switch to a `flash-lite` model, which has higher limits.
- `503 UNAVAILABLE`: Gemini is overloaded for a moment. The code retries with
  increasing waits; if it still fails, try again a bit later.
- `GEMINI_API_KEY is missing`: the `.env` file is not in the project folder, or the
  key line is empty.

## Automated tests and CI

The `tests/` folder has a pytest suite that checks the code itself, separately from
the accuracy evaluation below. Gemini is replaced by a fake that returns prepared
answers, so the tests need no API key, use no quota and run in a couple of seconds.

| File | What it checks |
|---|---|
| `test_classifier.py` | The agent logic: confident, reviewed and manual-review paths, not-a-complaint, the threshold boundary, validation rules, and the LangChain call |
| `test_graph.py` | The LangGraph workflow: its steps, each branch of the conditional edge, and the retry policy |
| `test_api.py` | Every API endpoint and the web page, including error cases |
| `test_logging.py` | Log events, request IDs, and that complaint text never reaches the logs |
| `test_config.py` | `categories.yaml` and the test data: required categories, rule format, labels, task examples |
| `test_mcp_server.py` | The MCP tools called through the MCP server: tool discovery, results, manual-review status, clear errors, batch behaviour, and that complaint text is not logged |

To run them:

```
pip install -r requirements-dev.txt
pytest
```

GitHub Actions (`.github/workflows/tests.yml`) runs the same suite on every pull
request and every push to `main`, and changes are merged through pull requests once
the check passes.

## Testing and accuracy

The main test set is `tests/test_complaints_full.csv` with 98 messages, each with the
expected result:

| Group | Messages |
|---|---|
| General complaints in English, Hindi, Marathi, Hindi + English, Marathi + English, typos, and Tamil, Gujarati, Bengali and Telugu (includes the 5 examples from the task) | 45 |
| General multi-category and vague complaints | 6 |
| Farm complaints (seeds, fertilizer, pesticide, drip kits, solar pumps, sensors, sprayers, drones) in English, Hindi, Marathi and mixed | 24 |
| Not a complaint: greetings, names, phone number, thanks, "ok", "test", general questions | 16 |
| Greeting or name followed by a real problem | 4 |
| More vague complaints | 3 |

Results with `gemini-3.5-flash-lite` and a threshold of 0.7:

| Metric | Result |
|---|---|
| Overall accuracy | 97/98 (99.0%) |
| Exact category match | 96/98 (98.0%) |
| Accuracy without the 5 task examples | 92/93 (98.9%) |
| Farm complaints | 24/24 |
| Not a complaint detected correctly | 16/16 |
| Greeting or name followed by a problem | 4/4 |
| Vague complaints sent to manual review | 7/7 |
| Wrong auto-classifications | 1 |
| Processing errors | 0 |

The per-group breakdown and the list of failed cases are in
`tests/accuracy_report_full.md`, and every individual prediction is in
`tests/results_full.csv`.

### How I got here

I improved the system in a few rounds, re-running the tests after each change:

1. The first version scored 51/51 on the original 51 general complaints, but an exact
   match check showed it was adding extra categories that weren't separate problems
   (a phone that won't charge tagged as Device and Product). I tightened the rule for
   secondary categories, which reduced these from 4 to 2.
2. Typing "hello" went to manual review, which made no sense, so I added detection
   for messages that aren't complaints, with a reply asking how we can help. The first
   attempt also treated "how do I change my account email" as not a complaint and let
   a vague complaint through as Other. Both came from conflicting definitions, which I
   made consistent.
3. I adapted the categories to the company's farm products and added 24 farm complaints.
   These all passed, but the full 98-message run (`tests/accuracy_report_full_v1.md`)
   showed that rewriting the definitions in farm terms had broken some general cases
   (a TV that won't turn on became Other). I changed the definitions to cover both
   general and farm products.

That run scored 93/98. The failures and the fixes were:

- IDs 10 and 95, "how do I change the email on my account?", were treated as not a
  complaint instead of Other. The rule now says that questions about the customer's
  own order or account are requests, even when phrased as "how do I...".
- ID 28, "Mera TV on hi nahi ho raha" (my TV won't turn on), became Other, and ID 38,
  "prodct not wrking...", became Device Issue. Device Issue now lists consumer devices
  as well as farm equipment, and Product Issue again uses the task's own wording
  ("product not working, damaged, defective").

All four pass in the final run (97/98). The one remaining failure is ID 48, a
technician charging ₹500 extra for installation, which gets Installation Issue but not
Payment Issue as a second category. ID 57 (an agronomist who didn't visit and a
helpline that doesn't answer) gets an extra Installation Issue tag next to the correct
Service Issue. I left both as they are, since they are borderline multi-category cases
and further prompt changes would mostly be fitting the prompt to this test set.

The 5 example complaints from the task statement are also used as examples in
`categories.yaml`, so the model has effectively seen them. The report shows accuracy
without them as well. The test set is fairly small and I wrote it myself, so the
complaints are cleaner than real ones would be. I'd treat these results as a good
sanity check, not as proof of how it would do in production.

## Logging

Every request and every classification writes one log line as `key=value` pairs, so
the logs are easy to read and easy to search:

```
2026-12-08 14:29:38 INFO complaints event=request request_id=b5e3a8e0 method=POST path=/classify status=200 duration_ms=1340
2026-12-08 14:29:38 INFO complaints event=classified request_id=b5e3a8e0 text_length=31 language=Marathi category="Device Issue" status=auto_classified confidence=0.95 reviewed=False gemini_calls=1 duration_ms=1322
```

- Each request gets a short request ID. All lines from one request share it, and it is
  returned in the `X-Request-ID` response header, so a problem a user reports can be
  matched to the logs. If the caller sends its own `X-Request-ID`, that one is used.
- Gemini retries are logged as warnings (`event=gemini_retry`) and final failures as
  errors (`event=gemini_failed`, `event=classification_failed`), with the error type and
  HTTP code.
- The complaint text is never logged, because it can contain names, phone numbers or
  addresses. Only its length is. Error messages are left out for the same reason.
- `LOG_LEVEL` in `.env` controls how much is written (`DEBUG`, `INFO`, `WARNING`,
  `ERROR`). On Vercel the lines appear under the project's Logs tab.

The logic lives in `app/logging_config.py`, and `tests/test_logging.py` checks the
events, the request IDs, and that personal details from a complaint don't appear in
the logs.

## Deployment

The original version of this project is hosted on Vercel, and this repository keeps the
same setup. Vercel runs the FastAPI app as a serverless function
and redeploys automatically whenever I push to the `main` branch on GitHub.

Two small files make this work:

- `api/index.py` imports the existing FastAPI app from `app/main.py`. Vercel treats
  Python files in the `api` folder as functions, so this is just the entry point and
  no code is duplicated.
- `vercel.json` sends every URL (`/`, `/docs`, `/classify` and so on) to that function
  while keeping the original path, and makes sure `categories.yaml` and the page
  template are shipped with it, since the app reads them at startup.

The live demo runs at https://agentic-complaint-triage-ijlp.vercel.app/. The MCP server
is not part of it: MCP clients start the server on their own machine (see the MCP section
above), so the hosted demo is the web page and REST API of the same agent.

The API key is not in the repository. On Vercel it is stored as an environment
variable (`GEMINI_API_KEY`, together with `GEMINI_MODEL` and `CONFIDENCE_THRESHOLD`) in
the project settings, and the code reads it with `os.getenv` the same way it reads the
local `.env` file. The hosted demo uses a separate API key from the one I use for
development, so visitors to the demo can't use up the quota needed for testing.

Because the function only runs when a request comes in, there is no server that goes
to sleep. The first request after a quiet period can take a couple of seconds to start.
Serverless functions also have a time limit per request, which is fine for single
complaints but means a large `/classify/batch` request may time out on the demo.

A few things I ran into while setting it up:

- `requirements.txt` had been created with `pip freeze > requirements.txt` in Windows
  PowerShell, which saves the file as UTF-16. Vercel's build couldn't read it, so I
  re-saved it as UTF-8.
- With a plain rewrite rule, the app received `/api/index` as the path for every
  request and answered "Not Found". Using a `routes` entry instead passes the original
  path through.
- Vercel protects new deployments with a login by default, so I turned off Deployment
  Protection to make the demo link public.
- Every deployment gets its own URL that stays on that version, so the demo link is the
  project's production domain, which always points to the latest deployment.
- Notepad sometimes saved edited files as UTF-16 as well, so I check the encoding
  before pushing anything Vercel has to read.

To deploy your own copy: import the GitHub repository into Vercel, add the three
environment variables above in the project settings, turn off Deployment Protection if
the link should be public, and deploy. No build settings need to be changed.

## Project structure

```
api/
  index.py               entry point for Vercel (loads app/main.py)
app/
  main.py                web page routes and API endpoints
  graph.py               LangGraph workflow: state, steps, branching, retry policy
  classifier.py          settings, prompt, Gemini model (LangChain), validation
  logging_config.py      log format, request IDs, privacy-safe error details
  mcp_server.py          MCP server: the agent as tools for other AI agents
  schemas.py             Pydantic models for input and output
  templates/index.html   web page, filled in by FastAPI with Jinja2
scripts/
  mcp_demo.py            MCP client that starts the server and calls its tools
.github/workflows/
  tests.yml              runs pytest on every pull request and push to main
tests/
  conftest.py                  shared test setup: fake API key and fake Gemini
  test_*.py                    pytest suite (classifier, graph, API, logging, config, MCP)
  test_complaints_full.csv     main test set (98 messages)
  test_complaints.csv          original general test set (54 messages)
  test_complaints_agri.csv     farm complaints only (24 messages)
  evaluate.py                  runs a test set and writes a report
  accuracy_report_full.md      final results
  accuracy_report*.md          results from earlier rounds
  results*.csv                 individual predictions
categories.yaml          company description, categories, rules, reply messages
.env.example             settings template (copy to .env and add your key)
requirements.txt         libraries the app needs
requirements-dev.txt     plus tools for development (pytest, MCP SDK)
pytest.ini               pytest settings
vercel.json              Vercel routing and build settings
```

## Risk assessment

[RISK_ASSESSMENT.md](RISK_ASSESSMENT.md) reviews the project's risks and controls using the
NIST AI Risk Management Framework, the EU AI Act's risk levels and India's DPDP Act 2023,
and lists the gaps still open (such as masking personal data before it is sent to Gemini).

## Limitations

- It needs internet access and a working Gemini key, and each message takes one or
  two API calls, so speed depends on Gemini's response time.
- The confidence score comes from the model itself, so the 0.7 threshold may need
  adjusting on real data.
- Borderline complaints can get an extra secondary category, or miss one.
- The free tier limits how many messages can be processed per day, and the public demo
  has no login, so heavy use by others can use up the demo key's daily quota.
- The reply messages are in English only.
- Large batch requests can hit the serverless time limit on the hosted demo.

## What I'd add next

- A real human-in-the-loop step inside the LangGraph workflow (an interrupt that waits
  for a reviewer to approve or correct a low-confidence complaint before it continues).
- Tracing of every graph run (for example with LangSmith) to see each step's input,
  output and timing.
- Store classified complaints in a database (SQLite or Postgres) with a query endpoint,
  and expose a lookup tool through MCP.
- Extend the web page into a small dashboard for the support team, where they can see
  incoming complaints, filter them by category or status, and correct a category with
  one click.
- Map each category to the team that handles it and send the result to a ticketing or
  CRM system.
- Suggest a resolution for each complaint based on the company's own SOPs and knowledge
  base (retrieval based), so suggestions follow actual policy instead of being made up
  by the model.
- Reply to the customer in their own language.
- Use corrections from manual review as new test cases and examples.
- Test on a larger set of real, anonymised complaints and report precision and recall
  per category.
- Add authentication and rate limiting to the API.
