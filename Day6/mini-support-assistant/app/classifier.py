"""Task 1: prompt-engineered ticket classifier + golden-dataset evaluation.

Two prompt versions live in ``prompts/``:

- ``classifier_v1.txt`` -- a naive one/two-line prompt.
- ``classifier_v2.txt`` -- a structured prompt with Role, Context, Task,
  Output format, Constraints and few-shot Examples (including tricky,
  ambiguous cases).

With an API key configured, ``classify_ticket`` sends the prompt as the
system message and the ticket as the user message (temperature 0) and
parses the category out of the reply.

Offline fallback (no API key): a transparent, deterministic rule-based
classifier stands in for the LLM so the evaluation still runs end to end.
IMPORTANT: offline accuracy numbers come from this deterministic
fallback, NOT from an LLM. The fallback mirrors what each prompt asks
for:

- v1 = naive first-keyword-match: scan the ticket left to right and let
  the first category keyword decide. This is exactly the weakness of the
  v1 prompt -- it is misled by background details and page names.
- v2 = richer weighted rules reflecting the v2 prompt's guidance (main
  problem over first keyword, page names are weak signals, strong
  phrases like "charged twice" / "cannot sign in" / "changed the email
  address" outweigh weak ones), plus a small example-similarity bonus
  computed against the few-shot examples parsed from the v2 prompt file.

The rules are general keyword/phrase rules; they do not memorise the
golden tickets.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import PROJECT_ROOT, Settings
from app.llm import chat_completion

CATEGORIES = ("Billing", "Technical", "Account")
PROMPTS_DIR = PROJECT_ROOT / "prompts"
GOLDEN_PATH = PROJECT_ROOT / "golden.jsonl"


def load_prompt(version: str) -> str:
    """Return the classifier prompt text for ``version`` ("v1" or "v2")."""
    if version not in ("v1", "v2"):
        raise ValueError(f"unknown prompt version: {version!r} (expected 'v1' or 'v2')")
    return (PROMPTS_DIR / f"classifier_{version}.txt").read_text(encoding="utf-8").strip()


# --------------------------------------------------------------------------
# Offline deterministic fallback
# --------------------------------------------------------------------------

# v1: naive keyword lists. The first keyword found in the ticket wins.
_V1_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Billing": (
        "billing", "invoice", "charged", "charge", "payment", "refund",
        "subscription", "card", "price", "paid", "amount",
    ),
    "Technical": (
        "crash", "crashes", "crashed", "error", "bug", "slow", "freeze",
        "freezes", "frozen", "broken", "not working", "will not load",
        "loading", "blank", "app",
    ),
    "Account": (
        "password", "login", "sign in", "log in", "account", "email",
        "username", "locked", "profile", "reset",
    ),
}


def _first_keyword_match(ticket: str) -> str:
    """v1 fallback: category of the earliest keyword in the ticket."""
    text = ticket.lower()
    best_category, best_pos = None, len(text) + 1
    for category, keywords in _V1_KEYWORDS.items():
        for keyword in keywords:
            match = re.search(rf"\b{re.escape(keyword)}\b", text)
            if match and match.start() < best_pos:
                best_category, best_pos = category, match.start()
    return best_category or "Technical"  # no signal at all: default queue


# v2: weighted phrase rules. Strong "main problem" phrases score 3,
# ordinary category words score 2, weak/context words (page names, "app")
# score 1. Each pattern counts at most once per ticket.
_V2_RULES: dict[str, tuple[tuple[str, int], ...]] = {
    "Billing": (
        (r"charged twice|double charge|duplicate (charge|payment)|billed twice", 3),
        (r"refund", 2),
        (r"invoice", 2),
        (r"wrong amount|amount is wrong|overcharged", 2),
        (r"subscription", 2),
        (r"payment (failed|card|method)|card (was|is) (charged|declined|debited)", 2),
        (r"charged|charge|payment|billing|price|paid", 1),
    ),
    "Technical": (
        (r"crash(es|ed)?|freezes|frozen|will not load|won't load|not loading|blank (page|screen)", 3),
        (r"error|bug|broken|not working|fails|failed to load", 2),
        (r"slow|loading|app", 1),
    ),
    "Account": (
        (r"cannot (sign|log) in|can't (sign|log) in|locked out|account is locked", 3),
        (r"forgot (my )?password|changed (the |my )?email|update (the |my )?email|new email address", 3),
        (r"password|login|sign in|log in|locked|unlock|username|profile", 2),
        (r"account|email address|email", 1),
    ),
}

_STOPWORDS = {
    "the", "a", "an", "i", "my", "me", "to", "and", "or", "is", "it",
    "in", "on", "for", "of", "after", "when", "but", "so", "even",
    "though", "please", "keep", "keeps", "with", "have", "has",
}


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']+", text.lower()) if w not in _STOPWORDS}


def _prompt_examples() -> list[tuple[str, str]]:
    """Parse the few-shot examples out of the v2 prompt file.

    Expected line format: ``- [Billing] "example ticket"``
    """
    examples = []
    for line in load_prompt("v2").splitlines():
        match = re.match(r'-\s*\[(Billing|Technical|Account)\]\s*"(.*)"\s*$', line.strip())
        if match:
            examples.append((match.group(1), match.group(2)))
    return examples


def _weighted_match(ticket: str) -> str:
    """v2 fallback: weighted rules + small example-similarity bonus."""
    text = ticket.lower()
    scores: dict[str, float] = {category: 0.0 for category in CATEGORIES}
    for category, rules in _V2_RULES.items():
        for pattern, weight in rules:
            if re.search(rf"\b(?:{pattern})\b", text):
                scores[category] += weight

    # Example similarity: bonus (capped at 0.5, so it only breaks near
    # ties) based on shared content words with the closest few-shot
    # example of each category from the v2 prompt.
    ticket_words = _content_words(ticket)
    best_overlap: dict[str, int] = {category: 0 for category in CATEGORIES}
    for category, example in _prompt_examples():
        overlap = len(ticket_words & _content_words(example))
        best_overlap[category] = max(best_overlap[category], overlap)
    for category in CATEGORIES:
        scores[category] += min(0.5, 0.15 * best_overlap[category])

    # Highest score wins; ties break towards the category whose strong
    # signal appears first in the ticket, then by CATEGORIES order.
    def first_signal_pos(category: str) -> int:
        positions = [
            m.start()
            for pattern, weight in _V2_RULES[category]
            if weight == 3 and (m := re.search(rf"\b(?:{pattern})\b", text))
        ]
        return min(positions) if positions else len(text) + 1

    return max(
        CATEGORIES,
        key=lambda c: (scores[c], -first_signal_pos(c), -CATEGORIES.index(c)),
    )


def _offline_classify(ticket: str, version: str) -> str:
    if version == "v1":
        return _first_keyword_match(ticket)
    return _weighted_match(ticket)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def _parse_category(reply: str) -> str | None:
    for category in CATEGORIES:
        if re.search(rf"\b{category}\b", reply or "", flags=re.IGNORECASE):
            return category
    return None


def classify_ticket(ticket: str, version: str = "v2", settings: Settings | None = None) -> str:
    """Classify one ticket into Billing / Technical / Account.

    With an API key: real LLM call (prompt = system, ticket = user,
    temperature 0). Without a key: the deterministic offline fallback
    described in the module docstring.
    """
    prompt = load_prompt(version)  # also validates the version
    settings = settings or Settings.from_env()
    if not settings.has_api_key:
        return _offline_classify(ticket, version)

    message = chat_completion(
        [
            {"role": "system", "content": prompt},
            {"role": "user", "content": ticket},
        ],
        settings=settings,
        temperature=0,
    )
    category = _parse_category(message.get("content") or "")
    if category is None:
        # Unparseable reply: fall back to the offline rules rather than crash.
        return _offline_classify(ticket, version)
    return category


def load_golden(path: Path | None = None) -> list[dict]:
    """Load the golden dataset (JSONL: {"ticket": ..., "category": ...})."""
    lines = (path or GOLDEN_PATH).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def run_eval(version: str, settings: Settings | None = None) -> dict:
    """Run ``version`` over the golden dataset and report accuracy.

    Returns {version, correct, total, accuracy, results:[{ticket,
    expected, predicted, ok}]} and prints e.g. "v1: 8/12 (66.7%)".
    Offline (no API key) the numbers come from the deterministic
    fallback, not an LLM -- see the module docstring.
    """
    settings = settings or Settings.from_env()
    results = []
    for row in load_golden():
        predicted = classify_ticket(row["ticket"], version=version, settings=settings)
        results.append(
            {
                "ticket": row["ticket"],
                "expected": row["category"],
                "predicted": predicted,
                "ok": predicted == row["category"],
            }
        )
    correct = sum(1 for r in results if r["ok"])
    total = len(results)
    accuracy = correct / total if total else 0.0
    print(f"{version}: {correct}/{total} ({accuracy:.1%})")
    return {
        "version": version,
        "correct": correct,
        "total": total,
        "accuracy": accuracy,
        "results": results,
    }
