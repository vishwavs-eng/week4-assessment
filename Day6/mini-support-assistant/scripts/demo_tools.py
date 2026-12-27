"""Demo for Task 3 -- Tool Calling.

Run from the project root:

    .venv/bin/python scripts/demo_tools.py

Runs fully offline: an empty API key is forced so ``answer_with_tools``
uses its deterministic routing (customer/order id detection) instead of
calling an LLM. Orders come from the SQLite database at the default
``Settings.sqlite_path`` (``data/orders.db``), which is created and seeded
automatically on first use.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.tools import answer_with_tools, execute_tool  # noqa: E402


def main():
    # Force offline mode so the demo is deterministic with or without a
    # real OPENAI_API_KEY in the environment.
    settings = Settings(openai_api_key="")

    print("=== Task 3: Tool Calling demo (offline) ===\n")

    question = "Which plan is customer 2 on and where is order 1042?"
    print(f"Question: {question}")
    result = answer_with_tools(question, settings=settings)
    print("Tool calls:")
    for call in result["tool_calls"]:
        print(
            f"  - {call['name']}({call['arguments']}) "
            f"[{call['status']}] {call['result_summary']}"
        )
    print(f"Answer: {result['answer']}\n")

    print("--- Unknown customer / order ids (clean message, no crash) ---")
    for question in (
        "Which plan is customer 999 on?",
        "Where is order 9999?",
    ):
        result = answer_with_tools(question, settings=settings)
        print(f"Question: {question}")
        for call in result["tool_calls"]:
            print(
                f"  - {call['name']}({call['arguments']}) "
                f"[{call['status']}] {call['result_summary']}"
            )
        print(f"Answer: {result['answer']}\n")

    print("--- Unknown tool name (structured error, no crash) ---")
    result = execute_tool("get_weather", {"city": "Chennai"})
    print("execute_tool('get_weather', {'city': 'Chennai'})")
    print(f"Result: {result}")


if __name__ == "__main__":
    main()
