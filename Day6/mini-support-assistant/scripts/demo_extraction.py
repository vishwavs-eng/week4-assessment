"""Task 2 demo: structured extraction with Pydantic validation + retry.

Run from the project root:
    .venv/bin/python scripts/demo_extraction.py

Part A extracts the 5 sample tickets (real LLM in JSON mode if
OPENAI_API_KEY is set, otherwise the deterministic offline fallback).
Part B is a clearly labelled SIMULATED-model demo of the retry loop:
attempt 1 returns urgency 9 (invalid, must be 1-5), the validation
error is fed back, and attempt 2 returns a valid object.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.extraction import SAMPLE_TICKETS, extract_ticket_info  # noqa: E402


def part_a(settings: Settings) -> None:
    mode = "real LLM (JSON mode)" if settings.has_api_key else "offline deterministic fallback (no API key)"
    print(f"=== Part A: extract 5 sample tickets -- mode: {mode} ===")
    for i, text in enumerate(SAMPLE_TICKETS, start=1):
        result = extract_ticket_info(text, settings=settings)
        print(f"\n--- Sample ticket {i} ---")
        print(text)
        if result["ok"]:
            print(f"Extracted (attempts={result['attempts']}):")
            print(json.dumps(result["ticket"].model_dump(), indent=2))
        else:
            print(f"Extraction failed after {result['attempts']} attempts:")
            for error in result["errors"]:
                print(error)


def part_b() -> None:
    print("\n=== Part B: SIMULATED model demo of the validation retry loop ===")
    print("(Offline simulation: a fake model_fn stands in for the LLM so the")
    print(" retry behaviour can be shown without an API key.)")

    replies = [
        # Attempt 1: urgency 9 is outside the allowed 1-5 range.
        json.dumps({
            "customer_name": "Priya Sharma",
            "product": "MiniCRM",
            "issue_type": "Technical",
            "urgency": 9,
            "summary": "App crashes when opening the contacts page.",
        }),
        # Attempt 2: corrected after receiving the validation error.
        json.dumps({
            "customer_name": "Priya Sharma",
            "product": "MiniCRM",
            "issue_type": "Technical",
            "urgency": 5,
            "summary": "App crashes when opening the contacts page.",
        }),
    ]
    calls = {"count": 0}

    def simulated_model(messages):
        reply = replies[calls["count"]]
        calls["count"] += 1
        print(f"\nSimulated model, attempt {calls['count']}, returns: {reply}")
        if calls["count"] == 2:
            print("  (the validation error from attempt 1 was sent back in the")
            print("   messages, so the simulated model fixed the urgency)")
        return reply

    result = extract_ticket_info(SAMPLE_TICKETS[0], model_fn=simulated_model)

    for i, error in enumerate(result["errors"], start=1):
        print(f"\nAttempt {i} validation error (urgency must be 1-5):")
        print(error)
    if result["ok"]:
        print(f"\nAttempt {result['attempts']}: valid TicketInfo extracted successfully:")
        print(json.dumps(result["ticket"].model_dump(), indent=2))
    else:
        print(f"\nExtraction failed after {result['attempts']} attempts.")


def main() -> None:
    part_a(Settings.from_env())
    part_b()


if __name__ == "__main__":
    main()
