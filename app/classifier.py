"""
Core classifier: prompt + Gemini call + agentic reviewer step.

Flow:  classify  ->  (if unsure) reviewer re-checks  ->  decide
       auto_classified  OR  needs_manual_review
"""
import logging
import os
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.logging_config import error_details, log_event
from app.schemas import ClassificationResult, LLMClassification

# ---------- Settings ----------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.7"))
MANUAL_REVIEW_LABEL = "Needs Manual Review"

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing. Add it to the .env file.")

client = genai.Client(api_key=API_KEY)


# ---------- Load configurable categories ----------
def load_config(path: Path = PROJECT_ROOT / "categories.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


CONFIG = load_config()
CATEGORY_NAMES = [c["name"] for c in CONFIG["categories"]]
NOT_COMPLAINT_LABEL = "Not a Complaint"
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


# ---------- Call Gemini (with simple retry) ----------
def call_gemini(user_prompt: str, retries: int = 4) -> LLMClassification:
    for attempt in range(retries):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=LLMClassification,
                    temperature=0.0,
                ),
            )
            if response.parsed is not None:
                return response.parsed
            return LLMClassification.model_validate_json(response.text)
        except Exception as e:
            if attempt == retries - 1:
                log_event("gemini_failed", logging.ERROR, attempts=retries, **error_details(e))
                raise
            wait = 3 * 2 ** attempt  # wait 3s, 6s, 12s, then give up
            log_event("gemini_retry", logging.WARNING, attempt=attempt + 1,
                      wait_s=wait, **error_details(e))
            time.sleep(wait)


# ---------- Clean up the AI's answer with our own rules ----------
def clean(result: LLMClassification) -> tuple[LLMClassification, bool]:
    is_valid = result.primary_category in CATEGORY_NAMES
    result.confidence = max(0.0, min(1.0, result.confidence))
    result.secondary_categories = [
        c for c in dict.fromkeys(result.secondary_categories)
        if c in CATEGORY_NAMES and c != result.primary_category
    ]
    return result, is_valid


# ---------- Main function: the agent loop ----------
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
    started = time.perf_counter()
    text = text.strip()

    # Step 1: CLASSIFY (first attempt)
    first, valid = clean(call_gemini(f'Classify this customer complaint:\n"""{text}"""'))

    # Not a complaint (greeting, small talk): ask the customer to describe the problem
    if not first.is_complaint:
        result = ClassificationResult(
            complaint_text=text,
            detected_language=first.detected_language,
            is_mixed_language=first.is_mixed_language,
            primary_category=NOT_COMPLAINT_LABEL,
            secondary_categories=[],
            issue_summary=first.issue_summary,
            confidence=round(first.confidence, 2),
            sentiment=first.sentiment,
            status="not_a_complaint",
            reviewed_by_agent=False,
            reasoning=first.reasoning,
            message=RESPONSES.get("not_a_complaint", ""),
        )
        _log_result(result, gemini_calls=1, started=started)
        return result

    final, reviewed = first, False

    # Step 2: REFLECT (only if unsure or invalid category)
    if not valid or first.confidence < THRESHOLD:
        review_prompt = (
            f'Customer complaint:\n"""{text}"""\n\n'
            f"A first-pass classifier gave this result:\n{first.model_dump_json()}\n\n"
            "Its confidence was low or its category was invalid. Re-read the complaint "
            "carefully, compare it against EACH category definition and the rules, then "
            "give your final answer. If the complaint is genuinely too vague to classify, "
            "keep the confidence low."
        )
        final, valid = clean(call_gemini(review_prompt))
        reviewed = True

    # Step 3: DECIDE (our rule, not the AI's)
    needs_review = (not valid) or final.confidence < THRESHOLD
    if needs_review:
        primary = MANUAL_REVIEW_LABEL
        secondary = []
        reasoning = (f"AI best guess: {final.primary_category} "
                     f"(confidence {final.confidence:.2f}). {final.reasoning}")
        message = RESPONSES.get("needs_manual_review", "")
    else:
        primary, secondary, reasoning = (final.primary_category,
                                         final.secondary_categories, final.reasoning)
        message = RESPONSES.get("auto_classified", "").format(category=primary)

    result = ClassificationResult(
        complaint_text=text,
        detected_language=final.detected_language,
        is_mixed_language=final.is_mixed_language,
        primary_category=primary,
        secondary_categories=secondary,
        issue_summary=final.issue_summary,
        confidence=round(final.confidence, 2),
        sentiment=final.sentiment,
        status="needs_manual_review" if needs_review else "auto_classified",
        reviewed_by_agent=reviewed,
        reasoning=reasoning,
        message=message,
    )
    _log_result(result, gemini_calls=2 if reviewed else 1, started=started)
    return result