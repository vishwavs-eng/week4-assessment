import os
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_CRM_BASE_URL = "http://127.0.0.1:8001"

CUSTOMER_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "get_customer_details",
        "description": (
            "Get a customer's name, plan, email and city from the CRM. "
            "Use this when the user asks about a specific customer by ID."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "integer",
                    "description": "The numeric customer ID, for example 3.",
                }
            },
            "required": ["customer_id"],
            "additionalProperties": False,
        },
    },
}


def build_retry_session() -> requests.Session:
    retry = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def get_customer_details(
    customer_id: int,
    base_url: str | None = None,
    timeout: float = 5.0,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Call the mock CRM and return a clean result for the model.

    Errors are returned as data instead of raised, so the model can explain
    the problem to the user without seeing a stack trace.
    """
    crm_base_url = (
        base_url or os.getenv("CRM_BASE_URL", DEFAULT_CRM_BASE_URL)
    ).rstrip("/")
    http = session or build_retry_session()

    try:
        response = http.get(
            f"{crm_base_url}/customers/{customer_id}",
            timeout=timeout,
        )
    except requests.Timeout:
        return {
            "ok": False,
            "error": "The CRM service timed out. Please try again later.",
        }
    except requests.RequestException:
        return {
            "ok": False,
            "error": "The CRM service is unavailable. Please try again later.",
        }

    if response.status_code == 404:
        return {
            "ok": False,
            "error": f"Customer {customer_id} was not found.",
        }
    if response.status_code != 200:
        return {
            "ok": False,
            "error": (
                "The CRM service returned an error "
                f"({response.status_code}). Please try again later."
            ),
        }

    try:
        customer = response.json()
    except ValueError:
        return {
            "ok": False,
            "error": "The CRM service returned an invalid response.",
        }

    return {"ok": True, "customer": customer}
