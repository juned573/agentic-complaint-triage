"""
Logging for the complaint classifier.

Every log line is written as key=value pairs, for example:

    2026-12-08 14:02:11 INFO complaints event=classified request_id=a1b2c3d4
    category="Device Issue" status=auto_classified confidence=0.95 duration_ms=1340

That is easy to read and easy to search (for example in Vercel's log view).

Privacy: complaint text is never logged, because it can contain names, phone
numbers or addresses. Only its length is.
"""
import contextvars
import logging
import os

LOGGER_NAME = "complaints"

# The ID of the request being handled right now. The request middleware in
# app/main.py sets it, so every log line from one request carries the same ID.
request_id_var = contextvars.ContextVar("request_id", default="-")

logger = logging.getLogger(LOGGER_NAME)


def setup_logging() -> logging.Logger:
    """Configure the 'complaints' logger once. The level comes from LOG_LEVEL in .env."""
    if logger.handlers:  # already configured (e.g. after an auto-reload)
        return logger

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, None)
    if not isinstance(level, int):
        level = logging.INFO

    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def kv(**fields) -> str:
    """Turn fields into 'key=value' text. Values with spaces are put in quotes."""
    parts = []
    for key, value in fields.items():
        text = str(value)
        if text == "" or " " in text:
            text = '"' + text.replace('"', "'") + '"'
        parts.append(f"{key}={text}")
    return " ".join(parts)


def log_event(event: str, level: int = logging.INFO, **fields) -> None:
    """Write one log line with the event name, the current request ID and any fields."""
    logger.log(level, kv(event=event, request_id=request_id_var.get(), **fields))


def error_details(error: Exception) -> dict:
    """Safe facts about an error: its type and, for API errors, the HTTP code.
    The full message is left out because it could repeat the complaint text."""
    details = {"error": type(error).__name__}
    code = getattr(error, "code", None)
    if code is not None:
        details["code"] = code
    return details
