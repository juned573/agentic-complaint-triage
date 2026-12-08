"""
Classifier building blocks: settings, the prompt, the Gemini model (through
LangChain), and our own validation rules.

The workflow itself (classify -> review if unsure -> decide) lives in app/graph.py
as a LangGraph graph. classify_complaint() below runs it and logs the result.
"""
import logging
import os
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.logging_config import error_details, log_event
from app.schemas import ClassificationResult, LLMClassification

# ---------- Settings ----------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.7"))
MANUAL_REVIEW_LABEL = "Needs Manual Review"
NOT_COMPLAINT_LABEL = "Not a Complaint"

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing. Add it to the .env file.")


# ---------- Load configurable categories ----------
def load_config(path: Path = PROJECT_ROOT / "categories.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


CONFIG = load_config()
CATEGORY_NAMES = [c["name"] for c in CONFIG["categories"]]
RESPONSES = CONFIG.get("responses", {})


# ---------- Build the prompt from the YAML ----------
def build_system_prompt(config: dict) -> str:
    blocks = []
    for c in config["categories"]:
        block = f"### {c['name']}\n{c['description'].strip()}"
        if c.get("examples"):
            block += "\nExamples: " + " | ".join(c["examples"])
        blocks.append(block)
    rules = "\n".join(f"- {r}" for r in config.get("disambiguation_rules", []))
    names = ", ".join(c["name"] for c in config["categories"])

    company = " ".join(config.get("company_context", "an Indian company").split())
    return f"""You are an expert customer-complaint analyst for {company}.
You understand English, Hindi, Marathi and other Indian languages, including
mixed-language text (Hinglish, Marathi+English), romanized text, spelling
mistakes, slang and incomplete sentences.

Your job: understand the customer's ACTUAL problem from meaning and context
(not just keywords) and classify it.

CATEGORIES:
{chr(10).join(blocks)}

RULES FOR SIMILAR CATEGORIES:
{rules}

INSTRUCTIONS:
- primary_category MUST be exactly one of: {names}
- secondary_categories: ONLY when the customer describes a SEPARATE second
  problem (e.g. money debited AND product not delivered). Do NOT add a
  category just because it is related to, or a possible cause of, the same
  problem. Never repeat the primary category. Most complaints have an
  empty list.
- Use "Other" only when no category fits.
- is_complaint: false for greetings, thanks, "ok", small talk, test
  messages, a name or phone number on its own, and general information
  questions about the company or its products where no problem is described
  (e.g. company email or phone, office timings, product availability or price).
  is_complaint: true for any problem, any request that needs action on the
  customer's OWN order or account, even when phrased as a "how do I..."
  question (e.g. "how do I change the email on my account?", cannot log in),
  and any dissatisfaction even if vague ("not happy", "fix it").
  A greeting or a name followed by a problem IS a complaint.
  If false, set primary_category to "Other".
- If the customer is unhappy but does not say what the problem is, do not
  guess a category: keep confidence below 0.5 so a human reviews it.
- confidence must be honest: 0.9+ only when the problem is clear,
  0.5-0.7 when vague or ambiguous, below 0.5 when guessing.
- sentiment describes the customer's tone (Positive, Negative, Neutral).
- issue_summary must be ONE short sentence in English.
"""


SYSTEM_PROMPT = build_system_prompt(CONFIG)


# ---------- The model (LangChain + Gemini, structured output) ----------
# max_retries=0: retries are handled by the LangGraph RetryPolicy in app/graph.py,
# so failures are not retried twice.
model = ChatGoogleGenerativeAI(model=MODEL, api_key=API_KEY, temperature=0.0, max_retries=0)
structured_model = model.with_structured_output(LLMClassification)


def call_gemini(user_prompt: str) -> LLMClassification:
    """One call to Gemini. Returns an answer that already matches our schema."""
    answer = structured_model.invoke(
        [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_prompt)]
    )
    if isinstance(answer, dict):
        answer = LLMClassification.model_validate(answer)
    return answer


# ---------- Clean up the AI's answer with our own rules ----------
def clean(result: LLMClassification) -> tuple[LLMClassification, bool]:
    is_valid = result.primary_category in CATEGORY_NAMES
    result.confidence = max(0.0, min(1.0, result.confidence))
    result.secondary_categories = [
        c for c in dict.fromkeys(result.secondary_categories)
        if c in CATEGORY_NAMES and c != result.primary_category
    ]
    return result, is_valid


# ---------- Main function: run the agent graph ----------
def _log_result(result: ClassificationResult, gemini_calls: int, started: float) -> None:
    """One log line per classification. The complaint text itself is never logged."""
    log_event(
        "classified",
        text_length=len(result.complaint_text),
        language=result.detected_language,
        category=result.primary_category,
        status=result.status,
        confidence=result.confidence,
        reviewed=result.reviewed_by_agent,
        gemini_calls=gemini_calls,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )


def classify_complaint(text: str) -> ClassificationResult:
    """Classify one complaint by running it through the LangGraph workflow."""
    from app.graph import run_graph  # imported here because app.graph imports this module

    started = time.perf_counter()
    try:
        state = run_graph(text.strip())
    except Exception as e:
        log_event("gemini_failed", logging.ERROR, **error_details(e))
        raise

    result = state["result"]
    _log_result(result, gemini_calls=state["gemini_calls"], started=started)
    return result
