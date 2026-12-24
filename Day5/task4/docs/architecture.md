# Architecture — Integrated AI Assistant

![Architecture diagram](architecture.svg)

The same diagram as Mermaid (renders on GitHub):

```mermaid
flowchart LR
    User["User"] --> UI["Chat UI<br/>HTML + CSS + JS<br/>message list · upload · sources · draft"]
    UI -->|"fetch API"| API["FastAPI Assistant :8000<br/>/documents · /chat · /chat/stream · /draft-email<br/>session history · Pydantic · CORS allowlist"]
    API -->|"chunk + embed / retrieve"| Chroma[("Chroma Vector Store<br/>PDF/Word chunks<br/>file + page metadata")]
    API -->|"get_customer_details(customer_id)"| CRMTool["CRM Tool<br/>requests + retry + timeout"]
    CRMTool --> CRM["Mock CRM API :8001<br/>GET /customers/{id}"]
    API -->|"get_order_status / get_customer_orders"| OrderTools["Order Tools<br/>parameterised SQLAlchemy"]
    OrderTools --> PG[("PostgreSQL<br/>orders + order_items<br/>SELECT-only assistant_readonly")]
    API -.->|"if OPENAI_API_KEY set"| LLM["LLM (optional)<br/>grounded answer · tool choice<br/>structured email draft"]
    API --> Draft["Email Draft JSON<br/>subject + body<br/>draft only — never sent"]
    Draft --> UI
```

## How a request flows

1. **Document Q&A** — The user uploads a PDF/Word file in the UI.
   `POST /documents` extracts text (PyMuPDF / python-docx), chunks it,
   embeds it and stores it in Chroma with file-name and page metadata.
   `POST /chat` retrieves the top chunks, builds a grounded prompt and
   answers with sources. If nothing relevant is found, the answer is
   exactly `I don't know` with empty sources.
2. **Tool call** — For customer/order questions the assistant calls a
   tool instead of guessing: `get_customer_details` (mock CRM API) or
   `get_order_status` / `get_customer_orders` (PostgreSQL). With an LLM
   key the model chooses the tool and numeric parameters; without a key,
   clear questions are routed to the same tools offline. The response
   includes `tool_calls`, shown in the UI's **How I got this** panel.
3. **Refusal** — Unanswerable document questions return `I don't know`.
   With `logged_in_customer_id` set, another customer's orders are
   refused, and ownership is enforced inside the order query itself.
4. **Email draft** — `POST /draft-email` summarises the session history
   into structured JSON (`subject`, `body`) validated by Pydantic, in a
   formal or friendly tone. There is no SMTP/sending code: draft only.

## Safety boundaries

- The LLM never writes SQL; it only picks a tool and numeric parameters.
  All queries are parameterised and run as a SELECT-only DB user.
- CORS uses an explicit origin allowlist (`CORS_ORIGINS`); `*` is
  rejected at startup.
- Secrets come from environment variables; `.env` is gitignored and a
  secrets scanner (`scripts/check_secrets.py`) checks the project.
- Chat text is rendered with `textContent`, never `innerHTML`.
