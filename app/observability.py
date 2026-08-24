import json
from typing import Any


SENSITIVE_KEYS = {
    "customer",
    "email",
    "address",
    "internal",
    "risk_score",
    "warehouse_note",
    "support_tags",
}


def sanitize_for_log(value: Any) -> Any:
    """
    Remove internal/private fields before writing a debug trace.
    The order lookup already returns a sanitized result, but this is a
    second defensive layer for observability.
    """
    if isinstance(value, dict):
        return {
            key: sanitize_for_log(item)
            for key, item in value.items()
            if key.lower() not in SENSITIVE_KEYS
        }

    if isinstance(value, list):
        return [sanitize_for_log(item) for item in value]

    return value


def build_trace(
    session_id: str,
    user_message: str,
    history: list[dict[str, str]],
    response,
) -> dict[str, Any]:
    """Build a JSON-serializable, customer-data-safe agent trace."""
    return {
        "event": "agent_trace",
        "session_id": session_id,
        "user_message": user_message,
        "relevant_history": history[-8:],
        "intent": response.intent,
        "retrieval": [
            {
                "filename": chunk.filename,
                "heading": chunk.heading,
                "score": round(chunk.score, 4),
                "metadata": chunk.metadata,
            }
            for chunk in response.retrieved_chunks
        ],
        "tool_calls": sanitize_for_log(response.tool_calls),
        "handoff_recommended": response.handoff_recommended,
        "final_response": response.answer,
    }


def trace_as_json(trace: dict[str, Any]) -> str:
    return json.dumps(trace, indent=2, ensure_ascii=False, default=str)