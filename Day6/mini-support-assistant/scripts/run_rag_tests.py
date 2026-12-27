"""Run the Task 4 RAG test questions (6 answerable + 4 unanswerable).

Runs fully offline: hashing embeddings, no API key (extractive answers) and
a temporary Chroma directory. Prints a results table and writes
reports/rag_test_results.md.

Run from the project root:  python scripts/run_rag_tests.py
"""
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings  # noqa: E402
from app.rag import RagAssistant  # noqa: E402

# (question, expected fact substring, expected source page)
ANSWERABLE = [
    ("How much RAM does my computer need to run TaskFlow Pro?",
     "8 GB", 1),
    ("What templates are available when creating a project?",
     "Kanban", 2),
    ("Who can delete the workspace?",
     "Only the Owner", 3),
    ("When is the daily email digest sent?",
     "8:00 AM", 4),
    ("How often does the GitHub integration sync?",
     "every 5 minutes", 5),
    ("How much does the Pro plan cost per user per month when billed annually?",
     "$12", 6),
]

# Topics that are absent from the manual: must answer exactly "I don't know".
UNANSWERABLE = [
    "What is the stock price of TaskFlow Pro today?",
    "What will the weather in Chennai be tomorrow?",
    "How does the competitor product Asana compare on pricing?",
    "What is the home address of the CEO of TaskFlow Pro?",
]


def run() -> list[dict]:
    settings = Settings(openai_api_key="", embedding_provider="hashing")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        assistant = RagAssistant(
            settings=settings,
            manual_path=PROJECT_ROOT / "examples" / "product_manual.pdf",
            chroma_path=Path(tmp) / "chroma",
            embedding_provider="hashing",
        )
        for question, expected_fact, expected_page in ANSWERABLE:
            result = assistant.ask(question)
            pages = [s["page"] for s in result["sources"]]
            passed = (
                expected_fact.lower() in result["answer"].lower()
                and expected_page in pages
            )
            rows.append({
                "question": question,
                "expected": f"contains '{expected_fact}', page {expected_page}",
                "answer": result["answer"],
                "sources": pages,
                "passed": passed,
            })
        for question in UNANSWERABLE:
            result = assistant.ask(question)
            pages = [s["page"] for s in result["sources"]]
            passed = result["answer"] == "I don't know" and pages == []
            rows.append({
                "question": question,
                "expected": "exactly \"I don't know\", no sources",
                "answer": result["answer"],
                "sources": pages,
                "passed": passed,
            })
    return rows


def main() -> int:
    rows = run()
    print(f"{'#':<3} {'Result':<6} {'Sources':<10} Question")
    for i, row in enumerate(rows, start=1):
        print(f"{i:<3} {'PASS' if row['passed'] else 'FAIL':<6} "
              f"{str(row['sources']):<10} {row['question']}")
        print(f"    expected: {row['expected']}")
        print(f"    answer:   {row['answer']}")
    passed = sum(r["passed"] for r in rows)
    print(f"\n{passed}/{len(rows)} passed")

    report = PROJECT_ROOT / "reports" / "rag_test_results.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# RAG Test Results (Task 4)",
        "",
        "Offline run: hashing embeddings, no API key (extractive answers), "
        "temporary Chroma directory, sample manual "
        "`examples/product_manual.pdf`.",
        "",
        f"**{passed}/{len(rows)} passed** "
        f"(6 answerable + 4 unanswerable).",
        "",
        "| # | Question | Expected | Answer | Sources | Result |",
        "|---|----------|----------|--------|---------|--------|",
    ]
    for i, row in enumerate(rows, start=1):
        def cell(text):
            return str(text).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {i} | {cell(row['question'])} | {cell(row['expected'])} "
            f"| {cell(row['answer'])} | {cell(row['sources'])} "
            f"| {'PASS' if row['passed'] else 'FAIL'} |"
        )
    lines.append("")
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {report}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
