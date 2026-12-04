"""
Accuracy evaluation for the complaint classifier.

Run from the project folder:
    py -X utf8 tests\evaluate.py
Creates:
    tests/results.csv         - every prediction, row by row (opens in Excel)
    tests/accuracy_report.md  - summary tables for the documentation
"""
import csv
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # lets this script import the 'app' package

from app.classifier import MANUAL_REVIEW_LABEL, MODEL, THRESHOLD, classify_complaint  # noqa: E402

# Which test file to run: given on the command line, or the default one
TEST_FILE = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1
             else PROJECT_ROOT / "tests" / "test_complaints.csv")
SUFFIX = TEST_FILE.stem.replace("test_complaints", "")  # "" for default, "_agri" for agri
RESULTS_FILE = PROJECT_ROOT / "tests" / f"results{SUFFIX}.csv"
REPORT_FILE = PROJECT_ROOT / "tests" / f"accuracy_report{SUFFIX}.md"
DELAY_SECONDS = 5  # pause between complaints to respect the Gemini free-tier rate limit


def split(value: str) -> list:
    return [v.strip() for v in (value or "").split("|") if v.strip()]


def is_correct(expected_primary: str, expected_secondary: list, result) -> bool:
    # Vague complaints: correct only if the system sent them to a human
    if expected_primary == MANUAL_REVIEW_LABEL:
        return result.status == "needs_manual_review"
    # Otherwise: primary must be one of the expected categories, and every
    # expected category must appear somewhere in the prediction
    predicted = {result.primary_category, *result.secondary_categories}
    expected = {expected_primary, *expected_secondary}
    return result.primary_category in expected and expected <= predicted\

def is_exact(expected_primary: str, expected_secondary: list, result) -> bool:
    # Stricter: predicted categories must match expected EXACTLY (no extras, none missing)
    if expected_primary == MANUAL_REVIEW_LABEL:
        return result.status == "needs_manual_review"
    predicted = {result.primary_category, *result.secondary_categories}
    return predicted == {expected_primary, *expected_secondary}

def pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def main():
    with open(TEST_FILE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    print(f"Evaluating {len(rows)} complaints with {MODEL} (threshold {THRESHOLD})...\n")

    # ---------- 1. Run every test complaint ----------
    records = []
    for i, row in enumerate(rows, 1):
        exp_p = row["expected_category"].strip()
        exp_s = split(row.get("expected_secondary"))
        rec = {
            "id": row["id"], "group": row["group"], "source": row["source"],
            "text": row["text"], "expected": " + ".join([exp_p, *exp_s]),
            "predicted": "", "status": "", "confidence": "", "language": "",
            "sentiment": "", "reviewed_by_agent": "", "correct": False, "exact": False, "error": "",
        }
        try:
            r = classify_complaint(row["text"])
            rec.update(
                predicted=" + ".join([r.primary_category, *r.secondary_categories]),
                status=r.status, confidence=r.confidence, language=r.detected_language,
                sentiment=r.sentiment, reviewed_by_agent=r.reviewed_by_agent,
                correct=is_correct(exp_p, exp_s, r),
                exact=is_exact(exp_p, exp_s, r),
            )
        except Exception as e:
            rec["error"] = str(e)[:200]
        records.append(rec)

        mark = "PASS" if rec["correct"] else ("ERROR" if rec["error"] else "FAIL")
        print(f"[{i:>2}/{len(rows)}] {mark:<5} {rec['group']:<22} "
              f"expected: {rec['expected']:<35} got: {rec['predicted'] or rec['error']}")
        if i < len(rows):
            time.sleep(DELAY_SECONDS)

    # ---------- 2. Save row-level results (utf-8-sig so Excel shows Hindi/Marathi) ----------
    with open(RESULTS_FILE, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    # ---------- 3. Calculate metrics ----------
    total = len(records)
    correct = sum(r["correct"] for r in records)
    unseen = [r for r in records if r["source"] != "task_example"]
    unseen_correct = sum(r["correct"] for r in unseen)
    real = [r for r in records if r["expected"] not in (MANUAL_REVIEW_LABEL, "Not a Complaint")]
    auto = [r for r in real if r["status"] == "auto_classified"]
    auto_correct = sum(r["correct"] for r in auto)
    deferred = sum(1 for r in real if r["status"] == "needs_manual_review")
    vague = [r for r in records if r["expected"] == MANUAL_REVIEW_LABEL]
    vague_caught = sum(r["correct"] for r in vague)
    reviewed = sum(1 for r in records if r["reviewed_by_agent"] is True)
    errors = sum(1 for r in records if r["error"])
    exact = sum(r["exact"] for r in records)
    over_tagged = [r for r in records if r["correct"] and not r["exact"]]
    wrong_auto = sum(1 for r in records if r["status"] == "auto_classified" and not r["correct"])

    by_group = defaultdict(lambda: [0, 0])
    for r in records:
        by_group[r["group"]][0] += r["correct"]
        by_group[r["group"]][1] += 1

    # ---------- 4. Write the report ----------
    lines = [
        "# Accuracy Report",
        "",
        f"- Model: `{MODEL}`  |  Confidence threshold: `{THRESHOLD}`  |  Date: {date.today()}",
        f"- Test set: {total} complaints (`tests/{TEST_FILE.name}`)",
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Overall accuracy (all tests) | {correct}/{total} ({pct(correct, total)}) |",
        f"| Exact category match (no extra or missing categories) | {exact}/{total} ({pct(exact, total)}) |",
        f"| Accuracy on unseen tests (excluding task examples used in prompt) | {unseen_correct}/{len(unseen)} ({pct(unseen_correct, len(unseen))}) |",
        f"| Accuracy when auto-classified | {auto_correct}/{len(auto)} ({pct(auto_correct, len(auto))}) |",
        f"| Wrong auto-classifications (any message) | {wrong_auto} |",
        f"| Real complaints sent to manual review | {deferred}/{len(real)} |",
        f"| Vague complaints correctly sent to manual review | {vague_caught}/{len(vague)} |",
        f"| Reviewer agent triggered | {reviewed}/{total} |",
        f"| Processing errors | {errors} |",
        "",
        "## Accuracy by group",
        "",
        "| Group | Correct | Total | Accuracy |",
        "|---|---|---|---|",
    ]
    for group, (ok, n) in by_group.items():
        lines.append(f"| {group} | {ok} | {n} | {pct(ok, n)} |")

    failures = [r for r in records if not r["correct"]]
    lines += ["", "## Misclassified / failed cases", ""]
    if failures:
        lines += ["| ID | Group | Complaint | Expected | Predicted | Confidence |",
                  "|---|---|---|---|---|---|"]
        for r in failures:
            lines.append(f"| {r['id']} | {r['group']} | {r['text']} | {r['expected']} | "
                         f"{r['predicted'] or 'ERROR: ' + r['error']} | {r['confidence']} |")
    else:
        lines.append("None - all test complaints were handled correctly.")

   
    lines += ["", "## Over-tagged cases (correct primary, extra categories added)", ""]
    if over_tagged:
        lines += ["| ID | Complaint | Expected | Predicted |", "|---|---|---|---|"]
        for r in over_tagged:
            lines.append(f"| {r['id']} | {r['text']} | {r['expected']} | {r['predicted']} |")
    else:
        lines.append("None.")
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nSaved: {RESULTS_FILE.name} and {REPORT_FILE.name} in the tests folder")


if __name__ == "__main__":
    main()