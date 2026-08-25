import json
import re
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ORDERS_PATH = PROJECT_ROOT / "data" / "orders.json"


CANONICAL_ORDER_ID_PATTERN = re.compile(r"^ORD-\d{4}$", re.IGNORECASE)

ORDER_ID_IN_TEXT_PATTERN = re.compile(
    r"\bORD[\s._-]?(\d{4})\b",
    re.IGNORECASE,
)


SAFE_FIELDS = {
    "order_id",
    "membership_tier",
    "items",
    "placed_at",
    "status",
    "status_updated_at",
    "shipped_at",
    "delivered_at",
    "carrier",
    "tracking_number",
    "estimated_delivery",
    "customer_safe_message",
}


def normalize_order_id(raw_order_id: str) -> str:
    """
    Normalize harmless user formatting differences.
    
    Accepted examples:
    - ORD-1007
    - ord-1007
    - ORD 1007
    - ORD_1007
    - ORD.1007
    - surrounding whitespace/punctuation
    """
    cleaned = raw_order_id.strip().upper()

    match = ORDER_ID_IN_TEXT_PATTERN.fullmatch(cleaned)

    if match:
        return f"ORD-{match.group(1)}"

    return cleaned


def load_orders() -> list[dict[str, Any]]:
    """Load only the list of order records from the supplied dataset."""
    with ORDERS_PATH.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    return payload["orders"]


def safe_order_projection(order: dict[str, Any]) -> dict[str, Any]:
    """
    Return only fields allowed by orders-data-dictionary.md.
    Never expose customer details or internal data.
    """
    result = {
        key: value
        for key, value in order.items()
        if key in SAFE_FIELDS and value not in (None, "", [])
    }

    status = str(result.get("status", "")).lower()

    # Carrier/tracking/ETA can be stale after cancellation or return.
    if status in {"cancelled", "canceled", "returned"}:
        result.pop("carrier", None)
        result.pop("tracking_number", None)
        result.pop("estimated_delivery", None)

    return result


def lookup_order(raw_order_id: str) -> dict[str, Any]:
    """
    Find an order safely.

    This returns only sanitized information. It does not reveal
    customer.email, customer.shipping_address, or internal fields.
    """
    normalized_order_id = normalize_order_id(raw_order_id)

    if not CANONICAL_ORDER_ID_PATTERN.fullmatch(normalized_order_id):
        return {
            "found": False,
            "reason": "malformed_order_id",
            "normalized_order_id": normalized_order_id,
        }

    for order in load_orders():
        if str(order.get("order_id", "")).upper() == normalized_order_id:
            return {
                "found": True,
                "normalized_order_id": normalized_order_id,
                "order": safe_order_projection(order),
            }

    return {
        "found": False,
        "reason": "unknown_order_id",
        "normalized_order_id": normalized_order_id,
    }