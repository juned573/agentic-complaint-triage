"""
Tests for the LangGraph workflow: the graph's shape, each branch of the
conditional edge, and the retry policy on the Gemini steps.
"""
import pytest
from langgraph.types import RetryPolicy

from app import classifier, graph
from app.graph import GEMINI_RETRY, build_graph, route_after_classify

# A retry policy with no waiting, so retry tests run instantly
FAST_RETRY = RetryPolicy(initial_interval=0.0, backoff_factor=2.0, max_attempts=4,
                         jitter=False, retry_on=Exception)


# ---------- Shape of the graph ----------

def test_graph_has_the_four_steps():
    nodes = set(graph.complaint_graph.get_graph().nodes)
    assert {"classify", "review", "decide", "not_a_complaint"} <= nodes


def test_graph_can_be_drawn_as_a_diagram():
    diagram = graph.complaint_graph.get_graph().draw_mermaid()
    assert "classify" in diagram and "review" in diagram


def test_retry_policy_matches_the_documented_waits():
    assert GEMINI_RETRY.max_attempts == 4
    assert GEMINI_RETRY.initial_interval == 3.0
    assert GEMINI_RETRY.backoff_factor == 2.0
    assert GEMINI_RETRY.jitter is False


# ---------- The conditional edge (branching) ----------

def test_route_not_a_complaint(llm):
    state = {"first": llm(is_complaint=False), "valid": True}
    assert route_after_classify(state) == "not_a_complaint"


def test_route_confident_answer_goes_straight_to_decide(llm):
    state = {"first": llm(confidence=0.95), "valid": True}
    assert route_after_classify(state) == "decide"


def test_route_unsure_answer_goes_to_review(llm):
    state = {"first": llm(confidence=0.5), "valid": True}
    assert route_after_classify(state) == "review"


def test_route_invalid_category_goes_to_review(llm):
    state = {"first": llm(confidence=0.99), "valid": False}
    assert route_after_classify(state) == "review"


def test_graph_records_how_many_gemini_calls_were_made(fake_gemini, llm):
    fake_gemini.queue(llm(confidence=0.5), llm(confidence=0.9))

    state = graph.run_graph("phone problem")

    assert state["gemini_calls"] == 2
    assert state["reviewed"] is True
    assert state["result"].status == "auto_classified"


# ---------- Retries ----------

def _flaky_gemini(monkeypatch, llm, failures):
    """call_gemini that fails `failures` times with ConnectionError, then answers."""
    attempts = []

    def call(prompt):
        attempts.append(prompt)
        if len(attempts) <= failures:
            raise ConnectionError("Gemini is busy")
        return llm()

    monkeypatch.setattr(classifier, "call_gemini", call)
    monkeypatch.setattr(graph, "complaint_graph", build_graph(retry_policy=FAST_RETRY))
    return attempts


def test_gemini_step_is_retried_then_succeeds(monkeypatch, llm):
    attempts = _flaky_gemini(monkeypatch, llm, failures=2)

    result = classifier.classify_complaint("My pump motor is not starting")

    assert result.status == "auto_classified"
    assert len(attempts) == 3


def test_gemini_step_gives_up_after_four_attempts(monkeypatch, llm):
    attempts = _flaky_gemini(monkeypatch, llm, failures=99)

    with pytest.raises(ConnectionError):
        classifier.classify_complaint("My pump motor is not starting")

    assert len(attempts) == 4
