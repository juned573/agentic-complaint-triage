"""
FastAPI app: exposes the complaint classifier as a REST API.

Run:   uvicorn app.main:app --reload
Docs:  http://127.0.0.1:8000/docs
"""
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.classifier import CONFIG, MODEL, THRESHOLD, classify_complaint
from app.schemas import BatchComplaintRequest, ClassificationResult, ComplaintRequest

MAX_BATCH = 20  # protects the Gemini free-tier rate limit

app = FastAPI(
    title="Multilingual Complaint Classifier",
    description=(
        "Classifies customer complaints written in English, Hindi, Marathi, "
        "other Indian languages or mixed languages into configurable categories "
        "using Google Gemini, with an agentic low-confidence review step."
    ),
    version="1.0.0",
)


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


# ---------- Endpoints ----------
@app.get("/", include_in_schema=False)
def root():
    """Send visitors of the base URL to the interactive API docs."""
    return RedirectResponse(url="/docs")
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
            failures.append(BatchFailure(index=i, complaint_text=text, error=str(e)))

    return BatchResponse(
        total=len(request.complaints),
        succeeded=len(results),
        failed=len(failures),
        results=results,
        failures=failures,
    )