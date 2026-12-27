"""Task 3 -- Tool Calling for the Mini Support Assistant.

Two tools are exposed to the model:

- ``get_customer(customer_id)`` -- look a customer up in the mock
  ``CUSTOMERS`` dict below.
- ``get_order_status(order_id)`` -- look an order up in a small SQLite
  database (created and seeded automatically on first use).

``TOOL_SCHEMAS`` describes both tools in OpenAI function-calling format and
``execute_tool`` runs one tool by name, always returning a structured dict
(``{"ok": True, ...}`` or ``{"ok": False, "error": ...}``) instead of
raising, so a bad tool call from the model can never crash the assistant.

``answer_with_tools`` ties it together: with an API key the LLM decides
which tools to call; without one, a deterministic offline router (documented
on the function) calls the same tools so the demo and tests run anywhere.
"""
import json
import re
import sqlite3
from pathlib import Path

from app.config import PROJECT_ROOT, Settings
from app.llm import chat_completion

# ---------------------------------------------------------------------------
# Mock customer data
# ---------------------------------------------------------------------------
# Customer 2 is on the Premium plan, as the assessment's expected output
# requires: "Customer 2 is on the Premium plan and order 1042 is out for
# delivery."
CUSTOMERS = {
    1: {
        "id": 1,
        "name": "Priya",
        "plan": "Basic",
        "email": "priya@example.com",
        "city": "Chennai",
    },
    2: {
        "id": 2,
        "name": "Arun",
        "plan": "Premium",
        "email": "arun@example.com",
        "city": "Bengaluru",
    },
    3: {
        "id": 3,
        "name": "Rahul",
        "plan": "Standard",
        "email": "rahul@example.com",
        "city": "Mumbai",
    },
    4: {
        "id": 4,
        "name": "Meera",
        "plan": "Premium",
        "email": "meera@example.com",
        "city": "Hyderabad",
    },
    5: {
        "id": 5,
        "name": "Karthik",
        "plan": "Basic",
        "email": "karthik@example.com",
        "city": "Coimbatore",
    },
}

# ---------------------------------------------------------------------------
# Seed orders for the SQLite table. Order 1042 belongs to customer 2 and is
# out_for_delivery, matching the assessment's expected output.
# (id, customer_id, status, ordered_on, shipped_on, estimated_delivery)
# ---------------------------------------------------------------------------
SEED_ORDERS = (
    (1001, 1, "delivered", "2026-12-10", "2026-12-11", "2026-12-14"),
    (1002, 3, "processing", "2026-12-22", None, "2026-12-29"),
    (1003, 4, "shipped", "2026-12-20", "2026-12-21", "2026-12-26"),
    (1004, 5, "cancelled", "2026-12-18", None, None),
    (1005, 2, "delivered", "2026-12-05", "2026-12-06", "2026-12-09"),
    (1006, 1, "shipped", "2026-12-21", "2026-12-22", "2026-12-27"),
    (1007, 3, "processing", "2026-12-23", None, "2026-12-30"),
    (1042, 2, "out_for_delivery", "2026-12-21", "2026-12-22", "2026-12-25"),
)

MAX_TOOL_ROUNDS = 3

_SYSTEM_PROMPT = (
    "You are a helpful customer support assistant. Use the provided tools "
    "to look up customer and order information instead of guessing. When a "
    "question mentions both a customer and an order, call both tools. "
    "Answer concisely using only the tool results; if a tool reports that "
    "a customer or order was not found, say so plainly."
)


def _validate_id(value, field_name):
    """Return an error dict unless ``value`` is a plain ``int`` id.

    Booleans are rejected even though ``bool`` subclasses ``int``, and so
    are strings -- including injection attempts such as ``"2 OR 1=1"`` --
    floats, ``None`` and containers. Ids are only ever used as dict keys or
    bound SQL parameters, never interpolated into a query string.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return {
            "ok": False,
            "error": f"Invalid {field_name}: expected an integer id.",
        }
    return None


def get_customer(customer_id):
    """Look up a customer by id in the mock ``CUSTOMERS`` data.

    Returns ``{"ok": True, "customer": {...}}`` or
    ``{"ok": False, "error": "Customer X was not found."}``.
    """
    error = _validate_id(customer_id, "customer_id")
    if error:
        return error
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        return {"ok": False, "error": f"Customer {customer_id} was not found."}
    # Return a copy so callers cannot mutate the mock data.
    return {"ok": True, "customer": dict(customer)}


def _resolve_db_path(db_path):
    """Resolve the SQLite path, defaulting to ``Settings.sqlite_path``.

    Relative paths are resolved against the project root (not the current
    working directory) so the database lands in ``data/`` no matter where
    the script is launched from. Tests pass an absolute temp path.
    """
    if db_path is None:
        db_path = Settings.from_env().sqlite_path
    path = Path(db_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _connect(db_path):
    """Open the orders database, creating and seeding the table if needed.

    Seeding uses ``INSERT OR IGNORE`` keyed on the order id, so calling
    this repeatedly never duplicates rows or overwrites existing ones --
    it is safe (idempotent) on every lookup.
    """
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            ordered_on TEXT,
            shipped_on TEXT,
            estimated_delivery TEXT
        )
        """
    )
    connection.executemany(
        """
        INSERT OR IGNORE INTO orders
            (id, customer_id, status, ordered_on, shipped_on,
             estimated_delivery)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        SEED_ORDERS,
    )
    connection.commit()
    return connection


def get_order_status(order_id, db_path=None):
    """Look up an order's status in the SQLite orders table.

    The table is created and seeded on first use (see ``_connect``).
    Returns ``{"ok": True, "order": {...}}`` or
    ``{"ok": False, "error": "Order X was not found."}``. The lookup uses
    a parameterised query, so the id can never alter the SQL.
    """
    error = _validate_id(order_id, "order_id")
    if error:
        return error
    connection = _connect(db_path)
    try:
        row = connection.execute(
            """
            SELECT id, customer_id, status, ordered_on, shipped_on,
                   estimated_delivery
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return {"ok": False, "error": f"Order {order_id} was not found."}
    return {"ok": True, "order": dict(row)}


# ---------------------------------------------------------------------------
# OpenAI function-calling schemas handed to the model.
# ---------------------------------------------------------------------------
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_customer",
            "description": (
                "Look up a customer by id. Returns the customer's name, "
                "subscription plan, email and city."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "integer",
                        "description": "The numeric customer id, e.g. 2.",
                    }
                },
                "required": ["customer_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": (
                "Look up an order by id. Returns the order's status "
                "(processing, shipped, out_for_delivery, delivered or "
                "cancelled) and its dates."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "integer",
                        "description": "The numeric order id, e.g. 1042.",
                    }
                },
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    },
]

# Tool name -> (function, its single required argument name)
_TOOLS = {
    "get_customer": (get_customer, "customer_id"),
    "get_order_status": (get_order_status, "order_id"),
}


def execute_tool(name, arguments, db_path=None):
    """Run one tool by name and return its structured result dict.

    Never raises for bad input: an unknown tool name, non-dict arguments,
    a missing/unexpected argument or an invalid id all come back as
    ``{"ok": False, "error": ...}`` so the caller (or the model) can
    recover gracefully.
    """
    if not isinstance(name, str) or name not in _TOOLS:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    if isinstance(arguments, str):
        # Tolerate a raw JSON string, as models send arguments that way.
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return {
                "ok": False,
                "error": f"Invalid arguments for {name}: not valid JSON.",
            }
    if not isinstance(arguments, dict):
        return {
            "ok": False,
            "error": f"Invalid arguments for {name}: expected an object.",
        }
    function, required = _TOOLS[name]
    if required not in arguments:
        return {
            "ok": False,
            "error": f"Invalid arguments for {name}: missing '{required}'.",
        }
    unexpected = sorted(set(arguments) - {required})
    if unexpected:
        return {
            "ok": False,
            "error": (
                f"Invalid arguments for {name}: "
                f"unexpected argument(s): {', '.join(unexpected)}."
            ),
        }
    if name == "get_order_status":
        return function(arguments[required], db_path=db_path)
    return function(arguments[required])


def _human_status(status):
    """``out_for_delivery`` -> ``out for delivery`` for spoken answers."""
    return str(status).replace("_", " ")


def _summarize(name, result):
    """One-line human summary of a tool result, for logs and the demo."""
    if not result.get("ok"):
        return result.get("error", "Tool call failed.")
    if name == "get_customer":
        customer = result["customer"]
        return (
            f"Customer {customer['id']} ({customer['name']}) is on the "
            f"{customer['plan']} plan."
        )
    if name == "get_order_status":
        order = result["order"]
        return f"Order {order['id']} is {_human_status(order['status'])}."
    return "Tool call succeeded."


def _record(name, arguments, result):
    """Build one entry for the ``tool_calls`` list in the return value."""
    return {
        "name": name,
        "arguments": arguments,
        "status": "ok" if result.get("ok") else "error",
        "result_summary": _summarize(name, result),
    }


# ---------------------------------------------------------------------------
# Offline deterministic routing
# ---------------------------------------------------------------------------
_CUSTOMER_RE = re.compile(r"\bcustomer\s*(?:id\s*)?#?\s*(\d+)\b", re.IGNORECASE)
_ORDER_RE = re.compile(r"\border\s*(?:id\s*)?#?\s*(\d+)\b", re.IGNORECASE)


def _answer_offline(question, db_path=None):
    """Answer without an LLM by routing on ids mentioned in the question.

    Routing rules (deterministic, no guessing):

    - ``customer <id>`` (also ``customer id <id>`` / ``customer #<id>``)
      triggers ``get_customer``.
    - ``order <id>`` (also ``order id <id>`` / ``order #<id>``) triggers
      ``get_order_status``.
    - When both are present, both tools are called -- customer first, then
      order -- and the two findings are joined into one sentence, e.g.
      "Customer 2 is on the Premium plan and order 1042 is out for
      delivery."
    - An unknown id produces a clean "... was not found." clause instead
      of an error, and a question with no id at all asks for one.
    """
    customer_match = _CUSTOMER_RE.search(question)
    order_match = _ORDER_RE.search(question)

    clauses = []  # sentence fragments, without trailing periods
    tool_calls = []

    if customer_match:
        customer_id = int(customer_match.group(1))
        result = get_customer(customer_id)
        tool_calls.append(
            _record("get_customer", {"customer_id": customer_id}, result)
        )
        if result["ok"]:
            customer = result["customer"]
            clauses.append(
                f"Customer {customer_id} is on the {customer['plan']} plan"
            )
        else:
            clauses.append(result["error"].rstrip("."))

    if order_match:
        order_id = int(order_match.group(1))
        result = get_order_status(order_id, db_path=db_path)
        tool_calls.append(
            _record("get_order_status", {"order_id": order_id}, result)
        )
        if result["ok"]:
            clause = (
                f"Order {order_id} is "
                f"{_human_status(result['order']['status'])}"
            )
        else:
            clause = result["error"].rstrip(".")
        if clauses:
            # Mid-sentence: " ... and order 1042 is out for delivery."
            clause = clause[0].lower() + clause[1:]
        clauses.append(clause)

    if not clauses:
        return {
            "answer": (
                "I could not find a customer or order id in your question. "
                "Please ask about a customer (for example, 'customer 2') "
                "or an order (for example, 'order 1042')."
            ),
            "tool_calls": [],
        }
    return {"answer": " and ".join(clauses) + ".", "tool_calls": tool_calls}


# ---------------------------------------------------------------------------
# LLM-driven tool calling
# ---------------------------------------------------------------------------
def _answer_with_model(question, settings, db_path=None, model_fn=None):
    """Let the model pick tools, execute them, and feed results back.

    Loops for at most ``MAX_TOOL_ROUNDS`` rounds of tool calls; each round
    appends the assistant's tool-call message plus one ``role: "tool"``
    message per result, then asks the model again until it replies with a
    plain answer. ``model_fn(messages, tools) -> message dict`` is
    injectable so tests can mock the model without an API key.
    """
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    tool_calls = []

    def call_model():
        if model_fn is not None:
            return model_fn(messages, TOOL_SCHEMAS)
        return chat_completion(
            messages, settings=settings, tools=TOOL_SCHEMAS, tool_choice="auto"
        )

    for _round in range(MAX_TOOL_ROUNDS):
        message = call_model() or {}
        requested = message.get("tool_calls") or []
        if not requested:
            return {
                "answer": (message.get("content") or "").strip(),
                "tool_calls": tool_calls,
            }
        # Echo the assistant message back verbatim so the following tool
        # messages can reference its tool_call ids.
        messages.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": requested,
            }
        )
        for call in requested:
            function = call.get("function") or {}
            name = function.get("name")
            raw_arguments = function.get("arguments")
            if isinstance(raw_arguments, str):
                try:
                    arguments = json.loads(raw_arguments) if raw_arguments else {}
                except json.JSONDecodeError:
                    arguments = {}
                    result = {
                        "ok": False,
                        "error": (
                            f"Invalid arguments for {name}: not valid JSON."
                        ),
                    }
                    tool_calls.append(_record(name, arguments, result))
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id"),
                            "name": name,
                            "content": json.dumps(result),
                        }
                    )
                    continue
            elif isinstance(raw_arguments, dict):
                arguments = raw_arguments
            else:
                arguments = {}
            result = execute_tool(name, arguments, db_path=db_path)
            tool_calls.append(_record(name, arguments, result))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "name": name,
                    "content": json.dumps(result),
                }
            )

    # Tool-round budget exhausted: one last call for a final answer based
    # on the results already gathered. If the model still wants tools,
    # fall back to summarising what the tools returned.
    message = call_model() or {}
    answer = (message.get("content") or "").strip()
    if not answer:
        summaries = [call["result_summary"] for call in tool_calls]
        answer = " ".join(summaries) or "I could not answer that question."
    return {"answer": answer, "tool_calls": tool_calls}


def answer_with_tools(question, settings=None, db_path=None, model_fn=None):
    """Answer a support question, calling tools as needed.

    Returns ``{"answer": str, "tool_calls": [{name, arguments, status,
    result_summary}, ...]}`` listing every tool that was executed.

    - With an API key (or an injected ``model_fn`` for tests), the LLM is
      given ``TOOL_SCHEMAS`` and decides which tools to call; results are
      sent back to it and its final message becomes the answer.
    - Offline (no API key), deterministic routing is used instead: a
      ``customer <id>`` mention calls ``get_customer`` and an
      ``order <id>`` mention calls ``get_order_status`` -- both, in that
      order, when both appear -- and the answer is composed from the tool
      results. See ``_answer_offline`` for the exact rules. If the live
      API call fails, this offline path is used as a fallback.
    """
    if not isinstance(question, str) or not question.strip():
        return {
            "answer": (
                "Please ask a question about a customer (for example, "
                "'customer 2') or an order (for example, 'order 1042')."
            ),
            "tool_calls": [],
        }
    settings = settings or Settings.from_env()
    if model_fn is not None:
        return _answer_with_model(
            question, settings, db_path=db_path, model_fn=model_fn
        )
    if settings.has_api_key:
        try:
            return _answer_with_model(question, settings, db_path=db_path)
        except RuntimeError:
            # API unreachable / rejected: fall back to offline routing so
            # the assistant still answers from the same tools.
            pass
    return _answer_offline(question, db_path=db_path)
