"""
The agent workflow, built with LangGraph.

    START -> classify --(not a complaint)----> not_a_complaint -> END
                      --(unsure or invalid)--> review -> decide -> END
                      --(confident)----------> decide -> END

- State:  a shared dictionary (ComplaintState) that every step reads and updates.
- Nodes:  classify, review, not_a_complaint, decide. Each is a plain function.
- Edges:  fixed "go to next" links, plus one conditional edge after classify
          (route_after_classify) that picks the branch.
- Retry:  the two nodes that call Gemini retry up to 4 times, waiting 3, 6 and
          12 seconds, using LangGraph's RetryPolicy.

The decision itself (threshold, manual review) is made in code, never by the model.
"""
import logging
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

import app.classifier as clf
from app.logging_config import error_details, log_event
from app.schemas import ClassificationResult, LLMClassification


class ComplaintState(TypedDict, total=False):
    text: str                     # the complaint, already trimmed
    first: LLMClassification      # Gemini's first answer
    final: LLMClassification      # the answer the decision is based on
    valid: bool                   # is final.primary_category one of our categories?
    reviewed: bool                # did the review step run?
    gemini_calls: int             # how many Gemini calls succeeded
    result: ClassificationResult  # what the API and web page return


# Retry the Gemini steps up to 4 times, waiting 3, 6 and 12 seconds in between
GEMINI_RETRY = RetryPolicy(
    initial_interval=3.0,
    backoff_factor=2.0,
    max_attempts=4,
    jitter=False,
    retry_on=Exception,
)


def _ask_gemini(prompt: str) -> LLMClassification:
    """Call Gemini once. A failed attempt is logged; LangGraph then retries the node."""
    try:
        return clf.call_gemini(prompt)
    except Exception as e:
        log_event("gemini_attempt_failed", logging.WARNING, **error_details(e))
        raise


# ---------- Nodes ----------

def classify(state: ComplaintState) -> dict:
    """First attempt: ask Gemini to classify the complaint."""
    answer, valid = clf.clean(
        _ask_gemini(f'Classify this customer complaint:\n"""{state["text"]}"""')
    )
    return {"first": answer, "final": answer, "valid": valid,
            "reviewed": False, "gemini_calls": 1}


def review(state: ComplaintState) -> dict:
    """Second look: Gemini re-checks the complaint with its first answer in front of it."""
    prompt = (
        f'Customer complaint:\n"""{state["text"]}"""\n\n'
        f"A first-pass classifier gave this result:\n{state['first'].model_dump_json()}\n\n"
        "Its confidence was low or its category was invalid. Re-read the complaint "
        "carefully, compare it against EACH category definition and the rules, then "
        "give your final answer. If the complaint is genuinely too vague to classify, "
        "keep the confidence low."
    )
    answer, valid = clf.clean(_ask_gemini(prompt))
    return {"final": answer, "valid": valid, "reviewed": True,
            "gemini_calls": state["gemini_calls"] + 1}


def not_a_complaint(state: ComplaintState) -> dict:
    """Greeting, name, general question: ask the customer how we can help."""
    first = state["first"]
    return {"result": ClassificationResult(
        complaint_text=state["text"],
        detected_language=first.detected_language,
        is_mixed_language=first.is_mixed_language,
        primary_category=clf.NOT_COMPLAINT_LABEL,
        secondary_categories=[],
        issue_summary=first.issue_summary,
        confidence=round(first.confidence, 2),
        sentiment=first.sentiment,
        status="not_a_complaint",
        reviewed_by_agent=False,
        reasoning=first.reasoning,
        message=clf.RESPONSES.get("not_a_complaint", ""),
    )}


def decide(state: ComplaintState) -> dict:
    """Our rule, not the model's: below the threshold or invalid means manual review."""
    final = state["final"]
    needs_review = (not state["valid"]) or final.confidence < clf.THRESHOLD
    if needs_review:
        primary = clf.MANUAL_REVIEW_LABEL
        secondary = []
        reasoning = (f"AI best guess: {final.primary_category} "
                     f"(confidence {final.confidence:.2f}). {final.reasoning}")
        message = clf.RESPONSES.get("needs_manual_review", "")
    else:
        primary, secondary, reasoning = (final.primary_category,
                                         final.secondary_categories, final.reasoning)
        message = clf.RESPONSES.get("auto_classified", "").format(category=primary)

    return {"result": ClassificationResult(
        complaint_text=state["text"],
        detected_language=final.detected_language,
        is_mixed_language=final.is_mixed_language,
        primary_category=primary,
        secondary_categories=secondary,
        issue_summary=final.issue_summary,
        confidence=round(final.confidence, 2),
        sentiment=final.sentiment,
        status="needs_manual_review" if needs_review else "auto_classified",
        reviewed_by_agent=state["reviewed"],
        reasoning=reasoning,
        message=message,
    )}


# ---------- Branching ----------

def route_after_classify(state: ComplaintState) -> str:
    """The conditional edge: which node runs after classify."""
    first = state["first"]
    if not first.is_complaint:
        return "not_a_complaint"
    if not state["valid"] or first.confidence < clf.THRESHOLD:
        return "review"
    return "decide"


# ---------- Building the graph ----------

def build_graph(retry_policy: Optional[RetryPolicy] = GEMINI_RETRY):
    """Wire the nodes and edges together. Tests pass retry_policy=None to fail fast."""
    graph = StateGraph(ComplaintState)

    graph.add_node("classify", classify, retry_policy=retry_policy)
    graph.add_node("review", review, retry_policy=retry_policy)
    graph.add_node("not_a_complaint", not_a_complaint)
    graph.add_node("decide", decide)

    graph.add_edge(START, "classify")
    graph.add_conditional_edges(
        "classify", route_after_classify, ["not_a_complaint", "review", "decide"]
    )
    graph.add_edge("review", "decide")
    graph.add_edge("not_a_complaint", END)
    graph.add_edge("decide", END)

    return graph.compile()


complaint_graph = build_graph()


def run_graph(text: str) -> ComplaintState:
    """Run one complaint through the graph and return the final state."""
    return complaint_graph.invoke({"text": text})
