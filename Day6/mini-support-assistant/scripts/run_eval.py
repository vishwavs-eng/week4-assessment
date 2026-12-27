"""Task 1 demo: compare classifier prompt v1 vs v2 on the golden dataset.

Run from the project root:
    .venv/bin/python scripts/run_eval.py

With OPENAI_API_KEY set this evaluates the real LLM with each prompt.
Without a key it uses the deterministic offline fallback in
app/classifier.py (v1 = naive first-keyword-match, v2 = weighted rules
+ example similarity) -- offline numbers are NOT LLM results.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.classifier import run_eval  # noqa: E402
from app.config import Settings  # noqa: E402


def main() -> None:
    settings = Settings.from_env()
    mode = "real LLM" if settings.has_api_key else "offline deterministic fallback (no API key)"
    print(f"Golden-dataset evaluation -- mode: {mode}\n")

    v1 = run_eval("v1", settings=settings)
    v2 = run_eval("v2", settings=settings)

    print("\nTicket-by-ticket (expected | v1 | v2):")
    for r1, r2 in zip(v1["results"], v2["results"]):
        mark1 = "ok " if r1["ok"] else "MISS"
        mark2 = "ok " if r2["ok"] else "MISS"
        print(f"  [{r1['expected']:<9}] v1={r1['predicted']:<9} {mark1}  "
              f"v2={r2['predicted']:<9} {mark2}  {r1['ticket']}")

    diff = v2["accuracy"] - v1["accuracy"]
    print(f"\nv1 accuracy: {v1['correct']}/{v1['total']} ({v1['accuracy']:.1%})")
    print(f"v2 accuracy: {v2['correct']}/{v2['total']} ({v2['accuracy']:.1%})")
    print(f"Accuracy difference (v2 - v1): {diff:+.1%} "
          f"({v2['correct'] - v1['correct']:+d} tickets)")


if __name__ == "__main__":
    main()
