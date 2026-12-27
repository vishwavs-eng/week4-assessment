"""Task 1 tests: prompts, golden dataset, offline eval, mocked LLM path.

All tests force offline mode (empty API key) or mock the LLM -- no network.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from app import classifier  # noqa: E402
from app.classifier import classify_ticket, load_golden, load_prompt, run_eval  # noqa: E402
from app.config import PROJECT_ROOT, Settings  # noqa: E402

OFFLINE = Settings(openai_api_key="")


def test_golden_dataset_shape_and_balance():
    rows = load_golden()
    assert len(rows) == 12
    for row in rows:
        assert set(row) == {"ticket", "category"}
        assert row["ticket"].strip()
        assert row["category"] in classifier.CATEGORIES
    assert Counter(r["category"] for r in rows) == {
        "Billing": 4,
        "Technical": 4,
        "Account": 4,
    }


def test_prompt_files_exist():
    assert (PROJECT_ROOT / "prompts" / "classifier_v1.txt").exists()
    assert (PROJECT_ROOT / "prompts" / "classifier_v2.txt").exists()
    assert "Billing" in load_prompt("v1")
    assert "Technical" in load_prompt("v1")
    assert "Account" in load_prompt("v1")


def test_v2_prompt_has_all_six_parts():
    prompt = load_prompt("v2")
    for heading in ("Role", "Context", "Task", "Output format", "Constraints", "Examples"):
        assert f"# {heading}" in prompt
    # Few-shot examples for every category are present and parseable.
    examples = classifier._prompt_examples()
    assert {category for category, _ in examples} == set(classifier.CATEGORIES)
    assert len(examples) >= 6


def test_load_prompt_rejects_unknown_version():
    with pytest.raises(ValueError):
        load_prompt("v3")


def test_offline_eval_v1_accuracy():
    result = run_eval("v1", settings=OFFLINE)
    assert result["version"] == "v1"
    assert result["total"] == 12
    assert result["correct"] == 8
    assert result["accuracy"] == pytest.approx(8 / 12)
    assert len(result["results"]) == 12
    assert all(set(r) == {"ticket", "expected", "predicted", "ok"} for r in result["results"])


def test_offline_eval_v2_accuracy_beats_v1():
    v1 = run_eval("v1", settings=OFFLINE)
    v2 = run_eval("v2", settings=OFFLINE)
    assert v2["correct"] == 11
    assert v2["accuracy"] == pytest.approx(11 / 12)
    assert v2["accuracy"] > v1["accuracy"]


def test_offline_v2_handles_ambiguous_tickets():
    # Page names / background details must not decide the category.
    assert classify_ticket(
        "When I open the billing page, the app crashes immediately.",
        version="v2", settings=OFFLINE,
    ) == "Technical"
    assert classify_ticket(
        "After resetting my password, I noticed I was charged twice for the same plan.",
        version="v2", settings=OFFLINE,
    ) == "Billing"
    assert classify_ticket(
        "I never received my invoice email after I changed the email address on my account.",
        version="v2", settings=OFFLINE,
    ) == "Account"


def test_llm_path_uses_prompt_as_system_and_parses_reply(monkeypatch):
    calls = {}

    def fake_chat_completion(messages, *, settings=None, temperature=0,
                             response_format=None, tools=None, tool_choice=None):
        calls["messages"] = messages
        calls["temperature"] = temperature
        return {"role": "assistant", "content": "Billing"}

    monkeypatch.setattr(classifier, "chat_completion", fake_chat_completion)
    settings = Settings(openai_api_key="test-key")
    assert classify_ticket("I was charged twice.", version="v2", settings=settings) == "Billing"
    assert calls["messages"][0] == {"role": "system", "content": load_prompt("v2")}
    assert calls["messages"][1] == {"role": "user", "content": "I was charged twice."}
    assert calls["temperature"] == 0
