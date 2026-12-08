"""
FastAPI app: the web page (UI) and the REST API for the complaint classifier.

Run:   py -m uvicorn app.main:app --reload
Page:  http://127.0.0.1:8000/
Docs:  http://127.0.0.1:8000/docs
"""
import logging
import time
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.classifier import CATEGORY_NAMES, CONFIG, MODEL, THRESHOLD, classify_complaint
from app.logging_config import error_details, log_event, request_id_var, setup_logging
from app.schemas import BatchComplaintRequest, ClassificationResult, ComplaintRequest

setup_logging()

MAX_BATCH = 20          # protects the Gemini free-tier rate limit
MAX_TEXT_LENGTH = 1000  # longest complaint accepted from the web page

app = FastAPI(
    title="Complaint Intelligence Platform",
    description=(
        "Classifies customer complaints written in English, Hindi, Marathi, "
        "other Indian languages or mixed languages into configurable categories "
        "using Google Gemini, with an agentic low-confidence review step."
    ),
    version="1.0.0",
)


# ---------- Request logging ----------
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Give every request an ID, time it, and log one line when it finishes.
    The ID is also sent back in the X-Request-ID header, so a user's report can be
    matched to the log lines."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:8]
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as e:
        log_event("request_failed", logging.ERROR, method=request.method,
                  path=request.url.path, **error_details(e))
        raise
    else:
        response.headers["X-Request-ID"] = request_id
        log_event("request", method=request.method, path=request.url.path,
                  status=response.status_code,
                  duration_ms=round((time.perf_counter() - started) * 1000))
        return response
    finally:
        request_id_var.reset(token)


# The web page template lives in app/templates/index.html
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))

# Example complaints for the buttons on the web page: key -> (button label, text)
EXAMPLES = {
    "marathi": ("Marathi", "माझं डिव्हाइस चालू होत नाहीये."),
    "hinglish": ("Hinglish", "Seeds ka payment UPI se kiya, paisa kat gaya par order confirm nahi hua"),
    "hindi": ("Hindi, two problems", "पैसे कट गए लेकिन बीज की डिलीवरी नहीं हुई।"),
    "english": ("English", "Technician has not come to install the solar water pump yet."),
    "greeting": ("Greeting", "hello"),
    "vague": ("Vague", "Very disappointed with your company."),
}


# ---------- Web page helpers ----------
def render_page(request: Request, text: str = "", result=None, error: Optional[str] = None):
    """Fill in the page template and send it back."""
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "text": text,
            "result": result,
            "error": error,
            "examples": EXAMPLES,
            "categories": CATEGORY_NAMES,
            "threshold": THRESHOLD,
            "model": MODEL,
        },
    )


def classify_for_page(request: Request, text: str):
    """Check the text, classify it and show the page with the result or a friendly error."""
    text = (text or "").strip()
    if not text:
        return render_page(request, error="Please type a complaint first.")
    if len(text) > MAX_TEXT_LENGTH:
        return render_page(
            request, text=text,
            error=f"Please keep the complaint under {MAX_TEXT_LENGTH} characters.",
        )
    try:
        return render_page(request, text=text, result=classify_complaint(text))
    except Exception as e:
        log_event("classification_failed", logging.ERROR, source="web_page", **error_details(e))
        return render_page(
            request, text=text,
            error="The classification service is busy or unavailable right now. "
                  "Please try again in a minute.",
        )


# ---------- Web page ----------
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, example: Optional[str] = None):
    """The web page. /?example=marathi fills in and classifies an example complaint."""
    if example in EXAMPLES:
        return classify_for_page(request, EXAMPLES[example][1])
    return render_page(request)


@app.post("/", response_class=HTMLResponse, include_in_schema=False)
def home_submit(request: Request, text: str = Form("")):
    """Handles the Classify button on the web page."""
    return classify_for_page(request, text)


# ---------- Response shapes used only by the batch endpoint ----------
class BatchFailure(BaseModel):
    index: int
    complaint_text: str
    error: str


class BatchResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    results: List[ClassificationResult]
    failures: List[BatchFailure]


# ---------- API endpoints ----------
@app.get("/health")
def health():
    """Check the service is running and see current settings."""
    return {"status": "ok", "model": MODEL, "confidence_threshold": THRESHOLD}


@app.get("/categories")
def list_categories():
    """List the configured categories (loaded from categories.yaml)."""
    return {
        "categories": [
            {"name": c["name"], "description": c["description"].strip()}
            for c in CONFIG["categories"]
        ]
    }


@app.post("/classify", response_model=ClassificationResult)
def classify(request: ComplaintRequest):
    """Classify a single complaint."""
    if not request.text.strip():
        raise HTTPException(status_code=422, detail="Complaint text is empty.")
    try:
        return classify_complaint(request.text)
    except Exception as e:
        log_event("classification_failed", logging.ERROR, source="api", **error_details(e))
        raise HTTPException(status_code=503, detail=f"Classification service error: {e}")


@app.post("/classify/batch", response_model=BatchResponse)
def classify_batch(request: BatchComplaintRequest):
    """Classify up to 20 complaints. Failed items are reported, not fatal."""
    if len(request.complaints) > MAX_BATCH:
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_BATCH} complaints per batch.")

    results, failures = [], []
    for i, text in enumerate(request.complaints):
        if not text.strip():
            failures.append(BatchFailure(index=i, complaint_text=text, error="Empty complaint"))
            continue
        try:
            results.append(classify_complaint(text))
        except Exception as e:
            log_event("classification_failed", logging.ERROR, source="batch", index=i,
                      **error_details(e))
            failures.append(BatchFailure(index=i, complaint_text=text, error=str(e)))

    return BatchResponse(
        total=len(request.complaints),
        succeeded=len(results),
        failed=len(failures),
        results=results,
        failures=failures,
    )