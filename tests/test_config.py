"""
Tests for categories.yaml and the test data. These catch configuration mistakes
(missing categories, broken YAML structure, typos in labels) before they reach
the live app.
"""
import csv
from pathlib import Path

from app.classifier import CATEGORY_NAMES, CONFIG, RESPONSES, SYSTEM_PROMPT

REQUIRED_CATEGORIES = [
    "Product Issue", "Delivery Issue", "Installation Issue", "Payment Issue",
    "Service Issue", "Device Issue", "Other",
]
SPECIAL_LABELS = {"Needs Manual Review", "Not a Complaint"}
TEST_SET = Path(__file__).parent / "test_complaints_full.csv"


def test_all_required_categories_are_configured():
    assert set(REQUIRED_CATEGORIES) <= set(CATEGORY_NAMES)


def test_category_names_are_unique():
    assert len(CATEGORY_NAMES) == len(set(CATEGORY_NAMES))


def test_every_category_has_a_description():
    for category in CONFIG["categories"]:
        assert category["description"].strip(), f"{category['name']} has no description"


def test_disambiguation_rules_are_plain_text():
    # Catches a YAML indentation mistake that turns a rule into a nested list
    for rule in CONFIG["disambiguation_rules"]:
        assert isinstance(rule, str), f"Rule is not plain text: {rule!r}"


def test_reply_messages_exist_for_every_status():
    for key in ("not_a_complaint", "needs_manual_review", "auto_classified"):
        assert RESPONSES.get(key, "").strip(), f"Missing reply message: {key}"
    assert "{category}" in RESPONSES["auto_classified"]


def test_prompt_mentions_every_category():
    for name in CATEGORY_NAMES:
        assert name in SYSTEM_PROMPT


def test_test_set_uses_only_valid_labels():
    valid = set(CATEGORY_NAMES) | SPECIAL_LABELS
    with open(TEST_SET, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            labels = [row["expected_category"]] + [
                s.strip() for s in row["expected_secondary"].split("|") if s.strip()
            ]
            for label in labels:
                assert label in valid, f"Row {row['id']}: unknown label {label!r}"


def test_task_examples_are_in_the_test_set():
    task_examples = {
        "Product is not working properly.": "Product Issue",
        "मेरा प्रोडक्ट अभी तक डिलीवर नहीं हुआ।": "Delivery Issue",
        "माझं डिव्हाइस चालू होत नाहीये.": "Device Issue",
        "Payment deducted but order not confirmed.": "Payment Issue",
        "Installation अजून झालेलं नाही.": "Installation Issue",
    }
    with open(TEST_SET, encoding="utf-8-sig", newline="") as f:
        rows = {row["text"]: row["expected_category"] for row in csv.DictReader(f)}

    for text, category in task_examples.items():
        assert rows.get(text) == category, f"Task example missing or wrong: {text}"
