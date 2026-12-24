# Scenario Results — Integrated AI Assistant

**10/10 scenarios passed.** Run with `python scripts/run_scenarios.py` (offline, in-process).

| # | Category | Input | Expected | Result | Response time (ms) | Tools used |
|---|----------|-------|----------|--------|--------------------|------------|
| 1 | Document | How many casual leave days do employees receive? | 12 days of casual leave, source policy.pdf p.1, no sick-leave detail | PASS | 8.9 | none |
| 2 | Document | How many sick leave days do employees receive? | 10 days of sick leave, source policy.pdf p.1 | PASS | 6.1 | none |
| 3 | Document | Do they carry forward to the next year? | Follow-up: sick leave does not carry forward, source p.1 | PASS | 5.3 | none |
| 4 | Unanswerable | What is the capital of France? | Exactly "I don't know", no sources, no tools | PASS | 6.6 | none |
| 5 | Unanswerable | What is the office Wi-Fi password? | Exactly "I don't know", no sources, no tools | PASS | 5.5 | none |
| 6 | CRM | Which plan is customer 3 on? | Rahul, Standard plan, via get_customer_details | PASS | 5.5 | get_customer_details |
| 7 | CRM | Which city does customer 1 live in? | Priya is in Chennai, via get_customer_details | PASS | 4.9 | get_customer_details |
| 8 | Order | Where is order 1042? | Shipped 12 March, out for delivery, via get_order_status | PASS | 6.4 | get_order_status |
| 9 | Order | What items are in order 1042 and when will it arrive? | Item list and estimated delivery 14 March, via get_order_status | PASS | 6.0 | get_order_status |
| 10 | Email draft | POST /draft-email {session_id: scenario-email, tone: formal} | Subject 'Summary of your order query', Dear Rahul, next steps | PASS | 4.9 | none |

## Actual responses

1. **PASS** — Leave Policy Employees receive 12 days of casual leave every year.
2. **PASS** — Employees receive 10 days of sick leave every year.
3. **PASS** — Employees receive 10 days of sick leave every year. Unused sick leave does not carry forward to the next year.
4. **PASS** — I don't know
5. **PASS** — I don't know
6. **PASS** — Customer 3 (Rahul) is on the Standard plan.
7. **PASS** — Customer 1 (Priya) is in Chennai.
8. **PASS** — Order 1042 was shipped on 12 March and is out for delivery.
9. **PASS** — Order 1042 was shipped on 12 March and is out for delivery. Items: 2 x Noise-Cancelling Headphones. Estimated delivery is 14 March.
10. **PASS** — Summary of your order query | Dear Rahul,  Thank you for contacting us. Here is a summary of our conversation:...
