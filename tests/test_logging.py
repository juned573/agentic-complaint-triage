"""
Tests for logging: the right events are written, every request gets an ID,
and complaint text (which can contain personal details) never appears in logs.
"""
import logging

import pytest
from fastapi.testclient import TestClient
from langgraph.types import RetryPolicy

from app import classifier, graph
from app.classifier import classify_complaint
from app.logging_config import LOGGER_NAME, kv
from app.main import app

client = TestClient(app)


@pytest.fixture
def logs(caplog):
    """Capture everything the 'complaints' logger writes during a test."""
    caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
    return caplog


def test_kv_quotes_values_with_spaces():
    assert kv(category="Device Issue", confidence=0.95) == 'category="Device Issue" confidence=0.95'


def test_classification_is_logged_without_the_complaint_text(fake_gemini, llm, logs):
    fake_gemini.queue(llm(primary_category="Device Issue"))
    complaint = "Ramesh Patil, 9876543210, my pump motor is not starting"

    classify_complaint(complaint)

    assert "event=classified" in logs.text
    assert 'category="Device Issue"' in logs.text
    assert "status=auto_classified" in logs.text
    assert f"text_length={len(complaint)}" in logs.text
    # Personal details from the complaint must never reach the logs
    assert "Ramesh" not in logs.text
    assert "9876543210" not in logs.text


def test_review_step_is_visible_in_the_log(fake_gemini, llm, logs):
    fake_gemini.queue(llm(confidence=0.5), llm(confidence=0.9))

    classify_complaint("phone problem")

    assert "reviewed=True" in logs.text
    assert "gemini_calls=2" in logs.text


def test_every_request_is_logged_and_gets_an_id(logs):
    response = client.get("/health")

    request_id = response.headers["X-Request-ID"]
    assert request_id
    assert "event=request" in logs.text
    assert "path=/health" in logs.text
    assert "status=200" in logs.text
    assert f"request_id={request_id}" in logs.text


def test_incoming_request_id_is_reused(logs):
    response = client.get("/health", headers={"X-Request-ID": "abc12345"})

    assert response.headers["X-Request-ID"] == "abc12345"
    assert "request_id=abc12345" in logs.text


def test_classification_and_request_share_the_same_id(fake_gemini, llm, logs):
    fake_gemini.queue(llm())

    client.post("/classify", json={"text": "pump broken"}, headers={"X-Request-ID": "same0001"})

    lines = [r.getMessage() for r in logs.records]
    assert any("event=classified" in line and "request_id=same0001" in line for line in lines)
    assert any("event=request " in line and "request_id=same0001" in line for line in lines)


def test_failed_gemini_attempt_is_logged_as_warning(monkeypatch, llm, logs):
    attempts = []

    def call(prompt):
        attempts.append(1)
        if len(attempts) < 2:
            raise ConnectionError("busy")
        return llm()

    fast_retry = RetryPolicy(initial_interval=0.0, max_attempts=4, jitter=False,
                             retry_on=Exception)
    monkeypatch.setattr(classifier, "call_gemini", call)
    monkeypatch.setattr(graph, "complaint_graph", graph.build_graph(retry_policy=fast_retry))

    classify_complaint("pump broken")

    warnings = [r for r in logs.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "event=gemini_attempt_failed" in warnings[0].getMessage()
    assert "error=ConnectionError" in warnings[0].getMessage()


def test_final_gemini_failure_is_logged_as_error(fake_gemini, logs):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    with pytest.raises(RuntimeError):
        classify_complaint("pump broken")

    errors = [r.getMessage() for r in logs.records if r.levelno == logging.ERROR]
    assert any("event=gemini_failed" in e for e in errors)


def test_failed_classification_on_the_page_is_logged_as_error(fake_gemini, logs):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    client.post("/", data={"text": "pump broken"})

    errors = [r.getMessage() for r in logs.records if r.levelno == logging.ERROR]
    assert any("event=classification_failed" in e and "error=RuntimeError" in e for e in errors)
