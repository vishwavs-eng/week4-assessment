# Failure Analysis — RAG Assistant (Task 4)

Setup for both runs: offline, hashing embeddings, no API key (extractive
answers), temporary Chroma directory, sample manual
`examples/product_manual.pdf` (9 pages, 27 chunks), relevance threshold 0.8
(the `Settings` default), top-3 retrieval. Questions: 6 answerable +
4 unanswerable, defined in `scripts/run_rag_tests.py`.

## First run: 6/10 passed

The first version scored extractive answer sentences by **raw keyword
overlap count** and accepted an answer if at least 2 query words matched and
at least 25% of the query words were covered. Four questions failed:

| # | Question | Wrong answer returned | Failure type |
|---|----------|------------------------|--------------|
| 1 | How much RAM does my computer need to run TaskFlow Pro? | "System requirements: TaskFlow Pro runs in a web browser and needs Windows 11 or macOS 13 Ventura or later." (page 1) | Generation (sentence selection) |
| 5 | How often does the GitHub integration sync? | "Integrations TaskFlow Pro integrates with Slack, GitHub, Google Drive, Microsoft Teams and Zapier." (page 5) | Generation (sentence selection) |
| 7 | What is the stock price of TaskFlow Pro today? | "enabled, that the project is not muted, and that TaskFlow Pro emails are not in your spam folder." (page 8) | Generation (relevance guard too weak); retrieval also returned this chunk at distance 0.710, under the 0.8 threshold |
| 10 | What is the home address of the CEO of TaskFlow Pro? | Same page-8 sentence as #7 | Generation (relevance guard too weak); retrieval distance 0.710, under the threshold |

The other 6 passed, including the weather and competitor unanswerable
questions, whose best retrieval distances (0.893 and 0.919) were above the
0.8 threshold and were correctly rejected at the retrieval stage.

### Classification

- **Q1 and Q5 — generation failures, not retrieval failures.** The correct
  chunk was retrieved in the top 3 both times (Q1: page 1 chunk at distance
  0.764; Q5: the "GitHub data syncs every 5 minutes" chunk at 0.796). The
  extractive step then picked the wrong sentence because raw overlap counts
  reward common words: for Q1, "TaskFlow Pro runs … and needs …" matched
  run/need/taskflow/pro (4 words), beating "Your computer should have at
  least 8 GB of RAM" (computer/ram, 2 words). For Q5, the heading sentence
  matched github/integration (2 words) and tied with the sync sentence
  (github/sync), and the tie went to the earlier sentence.
- **Q7 and Q10 — generation guard failures (with a retrieval false
  positive).** Because the product name appears on every page, chunks
  containing "TaskFlow Pro" scored distance 0.710, under the threshold, so
  retrieval passed irrelevant chunks through. The extractive guard then
  accepted a sentence matching only "taskflow" + "pro" — 2 words, 40–50%
  raw coverage — even though the distinctive words (stock, price, CEO, home,
  address) appear nowhere in the manual.

Root cause of all four: every query word counted equally, so common words
(product name, "need", "run") outweighed or substituted for the distinctive
words that actually identify the answer (RAM, sync, stock, CEO).

## The one fix: IDF-weighted sentence selection

In `app/rag.py`, extractive sentence scoring now weights each query token by
its inverse document frequency across the manual's chunks
(`log((N+1)/(df+1))`, N = 27 chunks):

- Tokens in more than a third of all chunks (e.g. "taskflow" and "pro", in
  18 of 27 chunks) get weight 0 — the product name is not evidence.
- Rare, distinctive tokens (ram, sync) get the highest weights.
- A query token absent from the manual (stock, CEO) gets the maximum
  weight, so questions about absent topics have low weighted coverage.
- A sentence is accepted only if it covers at least 35% of the question's
  total weighted tokens (replacing the raw "≥2 words and ≥25%" rule).

No other change was made: same manual, chunking, embeddings, threshold,
top-3 retrieval and questions.

## Second run: 10/10 passed

| # | Question | Answer after fix | Sources | Result |
|---|----------|------------------|---------|--------|
| 1 | How much RAM does my computer need to run TaskFlow Pro? | Your computer should have at least 8 GB of RAM and 2 GB of free disk space. | [1] | PASS (was FAIL) |
| 2 | What templates are available when creating a project? | When creating a project you can start from one of four templates: Blank, Kanban, Sprint, or Marketing Campaign. | [2] | PASS |
| 3 | Who can delete the workspace? | Only the Owner can delete the workspace, transfer ownership to another person, or change the billing plan. | [3] | PASS |
| 4 | When is the daily email digest sent? | The daily email digest is sent at 8:00 AM in your local time zone and summarises tasks due | [4] | PASS |
| 5 | How often does the GitHub integration sync? | GitHub data syncs every 5 minutes, so a new pull request appears on the task within about five minutes. | [5] | PASS (was FAIL) |
| 6 | How much does the Pro plan cost per user per month when billed annually? | The Pro plan costs $12 per user per month when billed annually, or $15 per user per month when billed monthly, and includes unlimited projects and 100 GB of storage. | [6] | PASS |
| 7 | What is the stock price of TaskFlow Pro today? | I don't know | [] | PASS (was FAIL) |
| 8 | What will the weather in Chennai be tomorrow? | I don't know | [] | PASS |
| 9 | How does the competitor product Asana compare on pricing? | I don't know | [] | PASS |
| 10 | What is the home address of the CEO of TaskFlow Pro? | I don't know | [] | PASS (was FAIL) |

Full machine-generated table: `reports/rag_test_results.md`
(`python scripts/run_rag_tests.py`).

## Known remaining limitations (extra probes, not part of the 10)

Probing beyond the 10 questions after the fix found honest weaknesses of the
offline hashing/extractive path, left as-is rather than stacking more fixes:

- "How long are daily backups retained?" → "I don't know". The correct
  page-9 chunk ranked first but at distance 0.817, just above the 0.8
  threshold, so it was rejected at retrieval. (A retrieval-threshold
  failure; raising the threshold would trade off against unanswerable
  questions.)
- "How much memory does my computer need?" → "I don't know". The manual says
  "RAM", not "memory"; hashing embeddings have no synonym knowledge.
- "What are the support hours?" → returned a page-9 fragment mentioning
  support hours but not the actual hours (Monday to Friday, 9 AM to 6 PM
  IST), because the sentence with the hours sits at a chunk boundary.
- Q4's answer sentence is truncated at a chunk boundary ("…summarises tasks
  due"), although the asked fact (8:00 AM) is present.

With an API key and Chroma's default embeddings, the LLM path
(`ANTI_HALLUCINATION_PROMPT`, temperature 0) is expected to handle synonyms
and chunk-boundary fragments better; that path is unit-tested with a fake
LLM but was not run against a real API here.
