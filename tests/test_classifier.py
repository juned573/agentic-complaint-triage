"""
Tests for the classifier's own logic: the agent loop (classify -> review -> decide)
and the validation rules. Gemini is always faked here. Retries are tested in
test_graph.py, because they are handled by the LangGraph graph.
"""
from langchain_core.messages import HumanMessage, SystemMessage

import pytest

from app import classifier
from app.classifier import RESPONSES, classify_complaint, clean


# ---------- The agent loop ----------

def test_confident_answer_is_auto_classified_without_review(fake_gemini, llm):
    fake_gemini.queue(llm(confidence=0.95))

    result = classify_complaint("My phone won't turn on")

    assert result.status == "auto_classified"
    assert result.primary_category == "Device Issue"
    assert result.reviewed_by_agent is False
    assert fake_gemini.calls == 1


def test_unsure_answer_is_reviewed_then_accepted(fake_gemini, llm):
    fake_gemini.queue(llm(confidence=0.5), llm(confidence=0.9))

    result = classify_complaint("phone problem")

    assert result.status == "auto_classified"
    assert result.reviewed_by_agent is True
    assert result.confidence == 0.9
    assert fake_gemini.calls == 2


def test_still_unsure_after_review_goes_to_manual_review(fake_gemini, llm):
    fake_gemini.queue(
        llm(primary_category="Other", confidence=0.4),
        llm(primary_category="Other", confidence=0.45),
    )

    result = classify_complaint("Not happy.")

    assert result.status == "needs_manual_review"
    assert result.primary_category == "Needs Manual Review"
    assert result.secondary_categories == []
    assert "AI best guess: Other" in result.reasoning
    assert result.message == RESPONSES["needs_manual_review"]


def test_invalid_category_triggers_review(fake_gemini, llm):
    fake_gemini.queue(
        llm(primary_category="Shipping Problem", confidence=0.99),  # not a real category
        llm(primary_category="Delivery Issue", confidence=0.9),
    )

    result = classify_complaint("Order not delivered")

    assert result.status == "auto_classified"
    assert result.primary_category == "Delivery Issue"
    assert result.reviewed_by_agent is True


def test_invalid_category_after_review_goes_to_manual_review(fake_gemini, llm):
    fake_gemini.queue(
        llm(primary_category="Made Up", confidence=0.99),
        llm(primary_category="Still Made Up", confidence=0.99),
    )

    result = classify_complaint("something")

    assert result.status == "needs_manual_review"


def test_not_a_complaint_skips_review(fake_gemini, llm):
    fake_gemini.queue(llm(is_complaint=False, primary_category="Other", confidence=1.0))

    result = classify_complaint("hello")

    assert result.status == "not_a_complaint"
    assert result.primary_category == "Not a Complaint"
    assert result.message == RESPONSES["not_a_complaint"]
    assert fake_gemini.calls == 1


def test_confidence_exactly_at_threshold_is_accepted(fake_gemini, llm):
    fake_gemini.queue(llm(confidence=classifier.THRESHOLD))

    result = classify_complaint("Pump motor not starting")

    assert result.status == "auto_classified"
    assert fake_gemini.calls == 1


def test_auto_classified_message_names_the_category(fake_gemini, llm):
    fake_gemini.queue(llm(primary_category="Payment Issue"))

    result = classify_complaint("Payment deducted but order not confirmed.")

    assert "Payment Issue" in result.message


def test_multiple_categories_are_kept(fake_gemini, llm):
    fake_gemini.queue(
        llm(primary_category="Payment Issue", secondary_categories=["Delivery Issue"])
    )

    result = classify_complaint("Money deducted and seeds not delivered")

    assert result.primary_category == "Payment Issue"
    assert result.secondary_categories == ["Delivery Issue"]


def test_complaint_text_is_trimmed(fake_gemini, llm):
    fake_gemini.queue(llm())

    result = classify_complaint("   My TV is not working   ")

    assert result.complaint_text == "My TV is not working"


def test_gemini_failure_is_passed_on(fake_gemini):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    with pytest.raises(RuntimeError):
        classify_complaint("anything")


# ---------- Validation rules (clean) ----------

def test_clean_removes_duplicate_invalid_and_primary_from_secondary(llm):
    answer = llm(
        primary_category="Payment Issue",
        secondary_categories=["Delivery Issue", "Delivery Issue", "Payment Issue", "Made Up"],
    )

    cleaned, valid = clean(answer)

    assert valid is True
    assert cleaned.secondary_categories == ["Delivery Issue"]


@pytest.mark.parametrize("raw, expected", [(1.7, 1.0), (-0.2, 0.0), (0.42, 0.42)])
def test_clean_keeps_confidence_between_0_and_1(llm, raw, expected):
    cleaned, _ = clean(llm(confidence=raw))
    assert cleaned.confidence == expected


def test_clean_flags_unknown_category(llm):
    _, valid = clean(llm(primary_category="Not A Real Category"))
    assert valid is False


# ---------- The Gemini call through LangChain ----------

class FakeStructuredModel:
    """Stands in for LangChain's structured Gemini model and records what it was sent."""

    def __init__(self, answer):
        self.answer = answer
        self.messages = None

    def invoke(self, messages):
        self.messages = messages
        return self.answer


def test_call_gemini_sends_system_prompt_and_complaint(monkeypatch, llm):
    fake = FakeStructuredModel(llm())
    monkeypatch.setattr(classifier, "structured_model", fake)

    result = classifier.call_gemini("Classify this: pump broken")

    assert result.primary_category == "Device Issue"
    system, human = fake.messages
    assert isinstance(system, SystemMessage) and system.content == classifier.SYSTEM_PROMPT
    assert isinstance(human, HumanMessage) and "pump broken" in human.content


def test_call_gemini_accepts_a_plain_dict_answer(monkeypatch, llm):
    monkeypatch.setattr(classifier, "structured_model", FakeStructuredModel(llm().model_dump()))

    result = classifier.call_gemini("anything")

    assert result.primary_category == "Device Issue"


def test_langchain_retries_are_switched_off():
    # Retries belong to the LangGraph RetryPolicy; LangChain must not retry as well
    assert classifier.model.max_retries == 0
