# RAG Test Results (Task 4)

Offline run: hashing embeddings, no API key (extractive answers), temporary Chroma directory, sample manual `examples/product_manual.pdf`.

**10/10 passed** (6 answerable + 4 unanswerable).

| # | Question | Expected | Answer | Sources | Result |
|---|----------|----------|--------|---------|--------|
| 1 | How much RAM does my computer need to run TaskFlow Pro? | contains '8 GB', page 1 | Your computer should have at least 8 GB of RAM and 2 GB of free disk space. | [1] | PASS |
| 2 | What templates are available when creating a project? | contains 'Kanban', page 2 | When creating a project you can start from one of four templates: Blank, Kanban, Sprint, or Marketing Campaign. | [2] | PASS |
| 3 | Who can delete the workspace? | contains 'Only the Owner', page 3 | Only the Owner can delete the workspace, transfer ownership to another person, or change the billing plan. | [3] | PASS |
| 4 | When is the daily email digest sent? | contains '8:00 AM', page 4 | The daily email digest is sent at 8:00 AM in your local time zone and summarises tasks due | [4] | PASS |
| 5 | How often does the GitHub integration sync? | contains 'every 5 minutes', page 5 | GitHub data syncs every 5 minutes, so a new pull request appears on the task within about five minutes. | [5] | PASS |
| 6 | How much does the Pro plan cost per user per month when billed annually? | contains '$12', page 6 | The Pro plan costs $12 per user per month when billed annually, or $15 per user per month when billed monthly, and includes unlimited projects and 100 GB of storage. | [6] | PASS |
| 7 | What is the stock price of TaskFlow Pro today? | exactly "I don't know", no sources | I don't know | [] | PASS |
| 8 | What will the weather in Chennai be tomorrow? | exactly "I don't know", no sources | I don't know | [] | PASS |
| 9 | How does the competitor product Asana compare on pricing? | exactly "I don't know", no sources | I don't know | [] | PASS |
| 10 | What is the home address of the CEO of TaskFlow Pro? | exactly "I don't know", no sources | I don't know | [] | PASS |
