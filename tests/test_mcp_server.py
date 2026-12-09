"""
Tests for the MCP server. The tools are called through the MCP server object itself,
as an MCP client would, with Gemini faked (no API key, quota or network needed).
"""
import asyncio
import json

import pytest

pytest.importorskip("mcp")

from app import mcp_server  # noqa: E402

server = mcp_server.server


def call(tool: str, arguments: dict) -> dict:
    """Call a tool through MCP and return its JSON result as a dict."""
    result = asyncio.run(server.call_tool(tool, arguments))
    assert not result.is_error
    return json.loads(result.content[0].text)


# ---------- Tool discovery ----------

def test_server_offers_the_three_tools():
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert set(tools) == {"classify_complaint", "classify_batch", "list_categories"}
    assert tools["classify_complaint"].input_schema["required"] == ["text"]
    assert tools["classify_batch"].input_schema["required"] == ["texts"]
    assert "needs_manual_review" in tools["classify_complaint"].description


def test_server_tells_agents_to_respect_manual_review():
    assert "needs_manual_review" in server.instructions


# ---------- classify_complaint ----------

def test_classify_complaint_returns_the_full_result(fake_gemini, llm):
    fake_gemini.queue(llm(primary_category="Device Issue", detected_language="Marathi"))

    data = call("classify_complaint", {"text": "माझं डिव्हाइस चालू होत नाहीये."})

    assert data["primary_category"] == "Device Issue"
    assert data["status"] == "auto_classified"
    assert data["detected_language"] == "Marathi"
    assert "confident" in data["status_meaning"]


def test_unsure_complaint_is_flagged_for_a_person(fake_gemini, llm):
    fake_gemini.queue(llm(primary_category="Other", confidence=0.4),
                      llm(primary_category="Other", confidence=0.45))

    data = call("classify_complaint", {"text": "Not happy."})

    assert data["status"] == "needs_manual_review"
    assert "a person must check" in data["status_meaning"]


def test_empty_text_returns_a_clear_error_without_calling_the_model(fake_gemini):
    data = call("classify_complaint", {"text": "   "})

    assert data == {"error": "The complaint text is empty."}
    assert fake_gemini.calls == 0


def test_too_long_text_returns_a_clear_error(fake_gemini):
    data = call("classify_complaint", {"text": "a" * 1001})

    assert "longer than 1000" in data["error"]
    assert fake_gemini.calls == 0


def test_model_failure_returns_an_error_instead_of_crashing(fake_gemini):
    fake_gemini.queue(RuntimeError("Gemini is down"))

    data = call("classify_complaint", {"text": "pump broken"})

    assert "unavailable" in data["error"]


# ---------- classify_batch ----------

def test_batch_keeps_order_and_reports_failures(fake_gemini, llm):
    fake_gemini.queue(llm(primary_category="Payment Issue"), RuntimeError("down"))

    data = call("classify_batch", {"texts": ["money deducted", "", "pump broken"]})

    assert data["total"] == 3 and data["succeeded"] == 1 and data["failed"] == 2
    assert data["results"][0]["primary_category"] == "Payment Issue"
    assert data["results"][1]["error"] == "The complaint text is empty."
    assert "unavailable" in data["results"][2]["error"]
    assert [r["index"] for r in data["results"]] == [0, 1, 2]


def test_batch_size_limit():
    data = call("classify_batch", {"texts": ["x"] * 21})
    assert "At most 20" in data["error"]


def test_empty_batch():
    assert "No complaints" in call("classify_batch", {"texts": []})["error"]


# ---------- list_categories ----------

def test_list_categories():
    data = call("list_categories", {})

    names = [c["name"] for c in data["categories"]]
    assert "Delivery Issue" in names and len(names) == 7
    assert data["confidence_threshold"] == 0.7
    assert set(data["statuses"]) == {"auto_classified", "needs_manual_review", "not_a_complaint"}


# ---------- Privacy ----------

def test_tool_calls_are_logged_without_the_complaint_text(fake_gemini, llm, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="complaints")
    fake_gemini.queue(llm())

    call("classify_complaint", {"text": "Ramesh Patil 9876543210 pump broken"})

    assert "event=mcp_tool_called" in caplog.text
    assert "tool=classify_complaint" in caplog.text
    assert "9876543210" not in caplog.text
