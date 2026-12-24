# Demo Script — Integrated AI Assistant (5 minutes)

A timed script showing document Q&A, a tool call, a refusal and the
email draft. A 2-minute condensed version and a backup plan are at the
end. The backup walkthrough video is `demo/backup_demo.mp4`
(captioned slides, clearly labelled as a backup walkthrough — not a
live recording).

## Before you start (not timed)

Start everything in order, in separate terminals:

```powershell
docker compose up -d
.\.venv312\Scripts\python.exe -m uvicorn crm_app.main:app --port 8001 --reload
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

Open <http://127.0.0.1:8000/> in the browser. Keep
`examples/policy.pdf` ready to upload. Do not restart the assistant
mid-demo: session history is in memory and the email draft needs it.

## 0:00–0:40 — Intro and architecture

**Say:** "This is the Integrated AI Assistant: one FastAPI backend with
four capabilities — document Q&A over uploaded files, a CRM tool, a
PostgreSQL order tool, and a draft-only email feature — behind a simple
chat UI."

**Show:** the chat page, then `docs/architecture.svg` (or the Mermaid
diagram in the README) for a few seconds. Point at UI → FastAPI →
Chroma / CRM / PostgreSQL.

## 0:40–1:50 — Document Q&A with sources

1. Click **Choose file**, select `examples/policy.pdf`, click
   **Upload**. Expected: "Uploaded policy.pdf (... chunks)".
2. Ask: **How many casual leave days do employees receive?**
   Expected: "Employees receive 12 days of casual leave every year."
   with **Sources: policy.pdf, page 1** under the answer.
3. Follow-up: **Do they carry forward to the next year?**
   Expected: casual leave does not carry forward (session memory makes
   the follow-up work).

**Say:** "Answers are grounded in the uploaded document and cite the
file and page."

## 1:50–3:00 — Tool call (order + CRM)

1. Ask: **Hi, I am Rahul. Where is order 1042?**
   Expected: "Order 1042 was shipped on 12 March and is out for
   delivery."
2. Open the **How I got this** panel under the answer.
   Expected: `get_order_status` with `order_id: 1042`, status ok.
3. Ask: **Which plan is customer 3 on?**
   Expected: "Customer 3 (Rahul) is on the Standard plan." via
   `get_customer_details`.

**Say:** "The assistant doesn't guess — it calls tools. The order tool
runs parameterised SQL as a read-only database user; the model never
writes SQL."

## 3:00–3:50 — Refusal

Ask: **What is the office Wi-Fi password?**
Expected: exactly **I don't know**, with no sources.

**Say:** "If the documents don't contain the answer, it refuses instead
of hallucinating. The same idea protects customer data: with a
logged-in customer set, asking for another customer's orders is
refused, and ownership is enforced inside the query."

(Optional, if time: in `/docs`, `POST /chat` with
`{"message": "Show orders for customer 1", "session_id": "demo", "logged_in_customer_id": 3}`
→ "I can only show orders for your own account.")

## 3:50–4:40 — Email draft

1. Leave the tone on **formal** and click **Draft email**.
2. Expected subject: **Summary of your order query**; body starts
   "Dear Rahul," lists the key points (order 1042 out for delivery,
   estimated 14 March) and ends with next steps, in an editable text
   area.

**Say:** "The draft is structured JSON validated by Pydantic — and it
is draft only. There is no send button and no mail-sending code."

## 4:40–5:00 — Closing and test evidence

**Say:** "Verified with 58 automated tests and a 10-scenario
end-to-end script — 10/10 passed, including two failures the script
found and we fixed. The scenario table and test report are in
`reports/`, and a secrets check confirms no hardcoded secrets."

Show `reports/scenario_results.md` briefly if time allows.

## Backup plan (if something is down)

- **PostgreSQL/CRM not running:** document Q&A, refusal and email draft
  still work. For the tool-call segment, show the scenario results
  table and the **How I got this** example in the README instead.
- **Assistant won't start:** check Python is 3.12 (`.venv312`), ports
  8000/8001 are free, and dependencies are installed
  (`pip install -r requirements.txt`). See README troubleshooting.
- **No live demo possible:** play `demo/backup_demo.mp4`, the captioned
  2-minute backup walkthrough, and narrate over it.

## 2-minute condensed version

| Time | Show |
|------|------|
| 0:00–0:20 | Intro + architecture diagram |
| 0:20–0:50 | Upload `policy.pdf`, casual-leave question, sources |
| 0:50–1:20 | "Where is order 1042?" + open **How I got this** |
| 1:20–1:35 | "What is the office Wi-Fi password?" → "I don't know" |
| 1:35–2:00 | Draft email (formal) + closing test numbers |
