"""
MCP server: lets AI assistants and other agents use the complaint triage agent as a tool.

MCP (Model Context Protocol) is a standard way for an AI application, such as Claude
Desktop, an IDE assistant or another agent, to discover and call tools. This server
offers three tools, all backed by the same LangGraph workflow as the web page and the
REST API:

    classify_complaint(text)    one complaint -> category, status, confidence, reply
    classify_batch(texts)       up to 20 complaints in one call
    list_categories()           the configured categories and what the statuses mean

Expected problems (empty text, text too long, the model service unavailable) are
returned as a clear "error" field instead of raising, so the calling agent can read
what went wrong and decide what to do next.

Run it (it talks over standard input/output, which is how MCP clients start servers):
    python -m app.mcp_server
"""
import sys
import uuid
from pathlib import Path

# Allow running as a plain script (python app/mcp_server.py), as some MCP clients do
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from app import classifier  # noqa: E402
from app.logging_config import error_details, log_event, request_id_var, setup_logging  # noqa: E402

MAX_TEXT_LENGTH = 1000
MAX_BATCH = 20

STATUS_MEANING = {
    "auto_classified": "The agent is confident; primary_category can be used.",
    "needs_manual_review": "The agent is not confident; a person must check this "
                           "complaint before acting on it.",
    "not_a_complaint": "A greeting or general question; reply with the message field.",
}

server = MCPServer(
    name="complaint-triage",
    title="Complaint Triage Agent",
    instructions=(
        "Classifies customer complaints written in English, Hindi, Marathi or mixed "
        "language into support categories. Use classify_complaint for one message and "
        "classify_batch for several. Always check the status field: needs_manual_review "
        "means a person must review the complaint, so do not act on its category "
        "automatically. Call list_categories to see the categories."
    ),
)


def _check_text(text: str):
    """Return an error message if the text cannot be classified, otherwise None."""
    if not text or not text.strip():
        return "The complaint text is empty."
    if len(text) > MAX_TEXT_LENGTH:
        return f"The complaint is longer than {MAX_TEXT_LENGTH} characters."
    return None


def _classify_one(text: str) -> dict:
    problem = _check_text(text)
    if problem:
        return {"error": problem}
    try:
        result = classifier.classify_complaint(text)
    except Exception as e:
        log_event("mcp_classification_failed", 40, **error_details(e))
        return {"error": "The classification service is unavailable. Try again later."}
    data = result.model_dump()
    data["status_meaning"] = STATUS_MEANING[result.status]
    return data


def _new_request_id(tool: str) -> None:
    """Give each tool call its own ID, so its log lines can be found together."""
    request_id_var.set(uuid.uuid4().hex[:8])
    log_event("mcp_tool_called", tool=tool)


@server.tool(
    description=(
        "Classify one customer complaint (English, Hindi, Marathi or mixed). Returns the "
        "category, status, confidence, detected language, sentiment, an English summary "
        "and a reply for the customer. If status is needs_manual_review, a person must "
        "check it."
    )
)
def classify_complaint(text: str) -> dict:
    _new_request_id("classify_complaint")
    return _classify_one(text)


@server.tool(
    description=(
        f"Classify up to {MAX_BATCH} customer complaints in one call. Returns one result "
        "per complaint, in the same order; a complaint that fails has an error field and "
        "does not stop the others."
    )
)
def classify_batch(texts: list[str]) -> dict:
    _new_request_id("classify_batch")
    if not texts:
        return {"error": "No complaints were given."}
    if len(texts) > MAX_BATCH:
        return {"error": f"At most {MAX_BATCH} complaints per call."}
    results = [{"index": i, **_classify_one(text)} for i, text in enumerate(texts)]
    failed = sum(1 for r in results if "error" in r)
    return {"total": len(texts), "succeeded": len(texts) - failed, "failed": failed,
            "results": results}


@server.tool(
    description=(
        "List the complaint categories this agent uses, with descriptions, the confidence "
        "threshold, and what each status means."
    )
)
def list_categories() -> dict:
    _new_request_id("list_categories")
    return {
        "categories": [
            {"name": c["name"], "description": " ".join(c["description"].split())}
            for c in classifier.CONFIG["categories"]
        ],
        "confidence_threshold": classifier.THRESHOLD,
        "statuses": STATUS_MEANING,
    }


def main() -> None:
    setup_logging()  # log lines go to standard error, which MCP leaves free for logs
    server.run()     # standard input/output transport


if __name__ == "__main__":
    main()
