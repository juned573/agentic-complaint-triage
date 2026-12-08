"""
Shared test setup (pytest loads this file automatically before the tests).

- A fake API key is set BEFORE the app is imported, so the tests never use a real
  key and also work on GitHub CI, where there is no .env file.
- The `fake_gemini` fixture replaces the real Gemini call with a stand-in that
  returns prepared answers, so the tests check our own logic without any network
  calls, quota or waiting.
"""
import os

# Must happen before "app" is imported. load_dotenv() never overrides values that
# are already set, so these win over a local .env file.
os.environ["GEMINI_API_KEY"] = "test-key-not-real"
os.environ["GEMINI_MODEL"] = "test-model"
os.environ["CONFIDENCE_THRESHOLD"] = "0.7"

import pytest  # noqa: E402

from app import classifier, graph  # noqa: E402
from app.schemas import LLMClassification  # noqa: E402


def make_llm(**overrides) -> LLMClassification:
    """A Gemini-style answer with sensible defaults. Override any field you need."""
    data = dict(
        is_complaint=True,
        detected_language="English",
        is_mixed_language=False,
        primary_category="Device Issue",
        secondary_categories=[],
        issue_summary="The device does not turn on.",
        confidence=0.95,
        sentiment="Negative",
        reasoning="The device has a power fault.",
    )
    data.update(overrides)
    return LLMClassification(**data)


class FakeGemini:
    """Stands in for call_gemini(): returns queued answers in order."""

    def __init__(self):
        self.answers = []
        self.prompts = []

    def queue(self, *answers):
        """Prepare the answers Gemini will 'give', in order. An Exception is raised instead."""
        self.answers.extend(answers)

    def __call__(self, user_prompt):
        self.prompts.append(user_prompt)
        if not self.answers:
            raise AssertionError("Gemini was called more times than the test expected")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer.model_copy(deep=True)

    @property
    def calls(self) -> int:
        return len(self.prompts)


@pytest.fixture
def fake_gemini(monkeypatch):
    """Replace the real Gemini call for the duration of one test.
    The graph is rebuilt without retries, so a failure is reported at once instead
    of being retried with real waits (retries are tested in test_graph.py)."""
    fake = FakeGemini()
    monkeypatch.setattr(classifier, "call_gemini", fake)
    monkeypatch.setattr(graph, "complaint_graph", graph.build_graph(retry_policy=None))
    return fake


@pytest.fixture
def llm():
    """Gives tests the make_llm() helper."""
    return make_llm
