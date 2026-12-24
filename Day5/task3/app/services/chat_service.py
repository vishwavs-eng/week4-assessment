import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.schemas import Source, ToolCallInfo
from app.services.conversation import ConversationStore, Message
from app.services.llm import (
    extractive_answer,
    generate_answer_with_tools,
    stream_answer,
)
from app.services.vector_store import DocumentVectorStore, RetrievedChunk
from app.tools.customer import get_customer_details
from app.tools.orders import get_customer_orders, get_order_status

FOLLOW_UP_WORDS = {
    "it", "that", "this", "they", "them", "those", "these", "he", "she",
}
CUSTOMER_FIELDS = {"plan", "email", "city", "name", "details", "customer"}


@dataclass(frozen=True)
class PreparedChat:
    question: str
    retrieval_query: str
    chunks: list[RetrievedChunk]
    sources: list[Source]
    history: list[Message]
    logged_in_customer_id: int | None = None
    tool_calls: list[ToolCallInfo] = field(default_factory=list)


class ChatService:
    def __init__(
        self,
        vector_store: DocumentVectorStore,
        conversations: ConversationStore,
    ) -> None:
        self.vector_store = vector_store
        self.conversations = conversations
        self.settings = vector_store.settings

    def prepare(
        self,
        message: str,
        session_id: str,
        logged_in_customer_id: int | None = None,
    ) -> PreparedChat:
        history = self.conversations.get_history(session_id)
        retrieval_query = self._retrieval_query(message, history)
        results = self.vector_store.search(retrieval_query, self.settings.top_k)
        chunks = [
            chunk
            for chunk in results
            if chunk.distance <= self.settings.relevance_threshold
        ]

        sources: list[Source] = []
        seen: set[tuple[str, int]] = set()
        for chunk in chunks:
            key = (chunk.file_name, chunk.page)
            if key not in seen:
                seen.add(key)
                sources.append(Source(file=chunk.file_name, page=chunk.page))

        return PreparedChat(
            question=message,
            retrieval_query=retrieval_query,
            chunks=chunks,
            sources=sources if chunks else [],
            history=history,
            logged_in_customer_id=logged_in_customer_id,
        )

    def answer(
        self,
        message: str,
        session_id: str,
        logged_in_customer_id: int | None = None,
    ) -> tuple[str, list[Source], list[ToolCallInfo]]:
        prepared = self.prepare(message, session_id, logged_in_customer_id)
        answer, sources = self._answer_prepared(prepared)
        self.conversations.add_exchange(session_id, message, answer)
        return answer, sources, prepared.tool_calls

    def stream(
        self,
        message: str,
        session_id: str,
        logged_in_customer_id: int | None = None,
    ):
        prepared = self.prepare(message, session_id, logged_in_customer_id)

        if self.settings.openai_api_key or self._tool_route(prepared):
            answer, sources = self._answer_prepared(prepared)
            tokens = iter(re.findall(r"\S+\s*", answer))
        elif not prepared.chunks:
            sources = []
            tokens = iter(["I don't know"])
        else:
            sources = prepared.sources
            tokens = stream_answer(
                self.settings,
                prepared.question,
                prepared.retrieval_query,
                prepared.chunks,
                prepared.history,
            )

        parts: list[str] = []
        for token in tokens:
            parts.append(token)
            yield token, None

        answer = "".join(parts).strip() or "I don't know"
        self.conversations.add_exchange(session_id, message, answer)
        yield None, (sources, prepared.tool_calls)

    def _answer_prepared(
        self, prepared: PreparedChat
    ) -> tuple[str, list[Source]]:
        if self.settings.openai_api_key:
            # The LLM chooses a tool and parameters; it never writes SQL.
            answer, tool_used = generate_answer_with_tools(
                self.settings,
                prepared.question,
                prepared.chunks,
                prepared.history,
                lambda name, args: self._execute_tool(name, args, prepared),
            )
            return answer, [] if tool_used else prepared.sources

        # Offline fallback routes clear tool questions to the same tools,
        # so the demo works without an LLM API key.
        route = self._tool_route(prepared)
        if route == "customer_orders":
            customer_id = self._customer_orders_id(prepared)
            if customer_id is None:
                return "Please log in to see your orders.", []
            result = self._execute_tool(
                "get_customer_orders", {"customer_id": customer_id}, prepared
            )
            return self._format_customer_orders_answer(result), []

        if route == "order_status":
            order_id = self._order_id(prepared)
            result = self._execute_tool(
                "get_order_status", {"order_id": order_id}, prepared
            )
            return self._format_order_answer(prepared.question, result), []

        if route == "customer_details":
            customer_id = self._customer_id(prepared)
            result = self._execute_tool(
                "get_customer_details", {"customer_id": customer_id}, prepared
            )
            return self._format_customer_answer(prepared.question, result), []

        if not prepared.chunks:
            return "I don't know", []

        return (
            extractive_answer(prepared.retrieval_query, prepared.chunks),
            prepared.sources,
        )

    def _execute_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        prepared: PreparedChat,
    ) -> dict[str, Any]:
        if name == "get_customer_details":
            result = get_customer_details(
                arguments.get("customer_id"),
                base_url=self.settings.crm_base_url,
                timeout=self.settings.crm_timeout,
            )
        elif name == "get_order_status":
            result = get_order_status(
                arguments.get("order_id"),
                logged_in_customer_id=prepared.logged_in_customer_id,
                database_url=self.settings.database_url,
            )
        elif name == "get_customer_orders":
            result = get_customer_orders(
                arguments.get("customer_id"),
                logged_in_customer_id=prepared.logged_in_customer_id,
                database_url=self.settings.database_url,
            )
        else:
            result = {"ok": False, "error": "That tool is not available."}

        # Record for the frontend 'How I got this' panel. Arguments are
        # reduced to the known numeric IDs and the result to a short
        # summary, so no raw rows or secrets are exposed.
        safe_arguments = {
            key: arguments[key]
            for key in ("customer_id", "order_id")
            if key in arguments
        }
        prepared.tool_calls.append(
            ToolCallInfo(
                name=name,
                arguments=safe_arguments,
                status="ok" if result.get("ok") else "error",
                result_summary=self._summarise_tool_result(name, result),
            )
        )
        return result

    @staticmethod
    def _summarise_tool_result(name: str, result: dict[str, Any]) -> str:
        if not result.get("ok"):
            return str(result.get("error", "The tool returned an error."))
        if name == "get_customer_details":
            customer = result.get("customer", {})
            return (
                f"Customer {customer.get('id')} ({customer.get('name')}), "
                f"{customer.get('plan')} plan, {customer.get('city')}."
            )
        if name == "get_order_status":
            order = result.get("order", {})
            status = str(order.get("status", "")).replace("_", " ")
            return f"Order {order.get('id')} is {status}."
        if name == "get_customer_orders":
            orders = result.get("orders", [])
            return (
                f"Found {len(orders)} recent orders for "
                f"customer {result.get('customer_id')}."
            )
        return "Tool completed successfully."

    def _tool_route(self, prepared: PreparedChat) -> str | None:
        if self._is_customer_orders_question(prepared):
            return "customer_orders"
        if self._order_id(prepared) is not None:
            return "order_status"
        if self._customer_id(prepared) is not None:
            return "customer_details"
        return None

    @staticmethod
    def _is_customer_orders_question(prepared: PreparedChat) -> bool:
        message = prepared.question.lower()
        return bool(
            re.search(r"orders?\s+(?:for|of)\s+customer\s*#?\s*\d+", message)
            or re.search(r"customer\s*#?\s*\d+(?:'s)?\s+orders?", message)
            or re.search(r"orders?\s+has\s+customer\s*#?\s*\d+", message)
            or re.search(r"\bmy orders?\b", message)
        )

    def _customer_orders_id(self, prepared: PreparedChat) -> int | None:
        message = prepared.question.lower()
        match = re.search(r"customer\s*#?\s*(\d+)", message)
        if match:
            return int(match.group(1))
        if "my order" in message:
            return prepared.logged_in_customer_id
        return None

    @staticmethod
    def _order_id(prepared: PreparedChat) -> int | None:
        message = prepared.question.lower()
        match = re.search(r"order\s*(?:id\s*)?#?\s*(\d+)", message)
        if match:
            return int(match.group(1))

        words = set(re.findall(r"[a-z]+", message))
        if words & FOLLOW_UP_WORDS and words & {
            "arrive", "delivery", "delivered", "shipped", "status", "when",
        }:
            for item in reversed(prepared.history):
                match = re.search(
                    r"order\s*(?:id\s*)?#?\s*(\d+)", item.content.lower()
                )
                if match:
                    return int(match.group(1))
        return None

    @staticmethod
    def _customer_id(prepared: PreparedChat) -> int | None:
        message = prepared.question.lower()
        match = re.search(r"customer\s*(?:id\s*)?#?\s*(\d+)", message)
        if match:
            return int(match.group(1))

        words = set(re.findall(r"[a-z]+", message))
        if not (words & CUSTOMER_FIELDS and words & FOLLOW_UP_WORDS):
            return None

        for item in reversed(prepared.history):
            match = re.search(
                r"customer\s*(?:id\s*)?#?\s*(\d+)", item.content.lower()
            )
            if match:
                return int(match.group(1))
        return None

    @staticmethod
    def _format_date(value: str | None) -> str:
        if not value:
            return ""
        parsed = date.fromisoformat(value)
        return f"{parsed.day} {parsed.strftime('%B')}"

    @classmethod
    def _format_order_answer(
        cls, question: str, result: dict[str, Any]
    ) -> str:
        if not result.get("ok"):
            return str(result.get("error", "The order database is unavailable."))

        order = result["order"]
        order_id = order["id"]
        status = order["status"]
        shipped = cls._format_date(order.get("shipped_at"))
        delivered = cls._format_date(order.get("delivered_at"))
        estimated = cls._format_date(order.get("estimated_delivery"))

        if status == "out_for_delivery":
            answer = (
                f"Order {order_id} was shipped on {shipped} "
                "and is out for delivery."
            )
        elif status == "delivered":
            answer = f"Order {order_id} was delivered on {delivered}."
        elif status == "shipped":
            answer = (
                f"Order {order_id} was shipped on {shipped}. "
                f"Estimated delivery is {estimated}."
            )
        elif status == "cancelled":
            answer = f"Order {order_id} was cancelled."
        else:
            answer = (
                f"Order {order_id} is being processed. "
                f"Estimated delivery is {estimated}."
            )

        # Scenario testing found that item / arrival questions were
        # answered with status only, even though the tool already returns
        # items and the estimated delivery date. Include them when asked.
        lowered = question.lower()
        if any(word in lowered for word in ("item", "product", "contain")):
            items = order.get("items") or []
            if items:
                listing = ", ".join(
                    f"{item['quantity']} x {item['product_name']}"
                    for item in items
                )
                answer += f" Items: {listing}."
        if (
            any(
                word in lowered
                for word in ("when", "arrive", "estimated", "delivery date")
            )
            and estimated
            and status not in ("delivered", "cancelled")
            and f"Estimated delivery is {estimated}" not in answer
        ):
            answer += f" Estimated delivery is {estimated}."
        return answer

    @classmethod
    def _format_customer_orders_answer(cls, result: dict[str, Any]) -> str:
        if not result.get("ok"):
            return str(result.get("error", "The order database is unavailable."))

        orders = result["orders"]
        customer_id = result["customer_id"]
        if not orders:
            return f"Customer {customer_id} has no orders."

        summary = ", ".join(
            f"{order['id']} ({order['status'].replace('_', ' ')}, "
            f"{cls._format_date(order['ordered_at'])})"
            for order in orders
        )
        return (
            f"Customer {customer_id} has {len(orders)} recent orders: "
            f"{summary}."
        )

    @staticmethod
    def _format_customer_answer(
        question: str, result: dict[str, Any]
    ) -> str:
        if not result.get("ok"):
            return str(result.get("error", "The CRM service is unavailable."))

        customer = result["customer"]
        customer_id = customer["id"]
        name = customer["name"]
        lowered = question.lower()

        if "plan" in lowered:
            return (
                f"Customer {customer_id} ({name}) is on the "
                f"{customer['plan']} plan."
            )
        if "email" in lowered:
            return f"Customer {customer_id} ({name})'s email is {customer['email']}."
        if "city" in lowered or "where" in lowered:
            return f"Customer {customer_id} ({name}) is in {customer['city']}."
        if "name" in lowered:
            return f"Customer {customer_id}'s name is {name}."

        return (
            f"Customer {customer_id} is {name}, on the {customer['plan']} "
            f"plan, based in {customer['city']}. Email: {customer['email']}."
        )

    @staticmethod
    def _retrieval_query(message: str, history: list[Message]) -> str:
        previous_questions = [
            item.content for item in history if item.role == "user"
        ]
        if not previous_questions:
            return message

        words = re.findall(r"[a-z]+", message.lower())
        is_follow_up = (
            len(words) <= 7
            or bool(FOLLOW_UP_WORDS & set(words))
            or message.lower().startswith(("and ", "what about", "how about"))
        )
        if is_follow_up:
            return f"{previous_questions[-1]} {message}"
        return message
