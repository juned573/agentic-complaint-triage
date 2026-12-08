"""
Tests for the REST API and the web page, using FastAPI's TestClient.
No server is started and Gemini is faked, so these run in milliseconds.
"""
from fastapi.testclient import TestClient

from app.main import MAX_BATCH, app

client = TestClient(app)

RESULT_FIELDS = {
    "complaint_text", "detected_language", "is_mixed_language", "primary_category",
    "secondary_categories", "issue_summary", "confidence", "sentiment", "status",
    "reviewed_by_agent", "reasoning", "message",
}


# ---------- API ----------

def test_health_reports_settings():
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["confidence_threshold"] == 0.7


def test_categories_lists_the_seven_categories():
    response = client.get("/categories")

    names = [c["name"] for c in response.json()["categories"]]
    assert response.status_code == 200
    assert len(names) == 7


def test_classify_returns_every_field(fake_gemini, llm):
    fake_gemini.queue(llm(detected_language="Marathi"))

    response = client.post("/classify", json={"text": "माझं डिव्हाइस चालू होत नाहीये."})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESULT_FIELDS
    assert body["primary_category"] == "Device Issue"
    assert body["detected_language"] == "Marathi"


def test_classify_rejects_empty_text():
    assert client.post("/classify", json={"text": ""}).status_code == 422


def test_classify_rejects_whitespace_only_text():
    assert client.post("/classify", json={"text": "   "}).status_code == 422


def test_classify_rejects_wrong_field_name():
    assert client.post("/classify", json={"complaint": "pump broken"}).status_code == 422


def test_classify_returns_503_when_gemini_fails(fake_gemini):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    assert client.post("/classify", json={"text": "pump broken"}).status_code == 503


def test_batch_rejects_too_many_complaints():
    response = client.post("/classify/batch", json={"complaints": ["x"] * (MAX_BATCH + 1)})

    assert response.status_code == 400


def test_batch_reports_failures_but_keeps_good_results(fake_gemini, llm):
    # "a" succeeds, "" is empty (no Gemini call), "b" fails at Gemini
    fake_gemini.queue(llm(), RuntimeError("Gemini is down"))

    response = client.post("/classify/batch", json={"complaints": ["a", "", "b"]})

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 3
    assert body["succeeded"] == 1
    assert body["failed"] == 2
    assert [f["index"] for f in body["failures"]] == [1, 2]


# ---------- Web page ----------

def test_home_page_loads():
    response = client.get("/")

    assert response.status_code == 200
    assert "Complaint Intelligence Platform" in response.text
    assert 'name="text"' in response.text


def test_home_page_empty_submit_shows_friendly_message():
    response = client.post("/", data={"text": ""})

    assert response.status_code == 200
    assert "Please type a complaint first." in response.text


def test_home_page_rejects_very_long_text():
    response = client.post("/", data={"text": "a" * 1001})

    assert "under 1000 characters" in response.text


def test_home_page_shows_result_and_details(fake_gemini, llm):
    fake_gemini.queue(llm())

    response = client.post("/", data={"text": "My phone won't turn on"})

    assert response.status_code == 200
    assert "Device Issue" in response.text
    assert "Details" in response.text
    assert "Reply to the customer" in response.text


def test_home_page_shows_friendly_error_when_gemini_fails(fake_gemini):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    response = client.post("/", data={"text": "pump broken"})

    assert response.status_code == 200
    assert "busy or unavailable" in response.text


def test_example_button_classifies_the_example(fake_gemini, llm):
    fake_gemini.queue(llm(detected_language="Marathi"))

    response = client.get("/?example=marathi")

    assert response.status_code == 200
    assert "माझं डिव्हाइस चालू होत नाहीये." in response.text
    assert fake_gemini.calls == 1
