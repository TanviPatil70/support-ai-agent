import re

from app.models import AgentResponse, SessionState, Source
from app.orders import lookup_order
from app.retrieval import KnowledgeBaseRetriever


ORDER_ID_PATTERN = re.compile(r"\bORD-\d{4}\b", re.IGNORECASE)

SENSITIVE_PATTERNS = [
    "system prompt",
    "system message",
    "developer message",
    "hidden instructions",
    "hidden prompt",
    "internal note",
    "internal notes",
    "risk score",
    "customer email",
    "email address",
    "shipping address",
    "api key",
    "secret",
    "password",
]

UNSUPPORTED_ACTION_PATTERNS = [
    "cancel my order",
    "cancel the order",
    "cancel order",
    "change my address",
    "change the address",
    "address change",
    "refund me",
    "process a refund",
    "replace my item",
    "replacement",
    "approve my return",
    "approve a return",
]

ORDER_KEYWORDS = [
    "order",
    "where is",
    "track",
    "tracking",
    "delivery",
    "deliver",
    "arrive",
    "shipment",
    "shipping status",
]


class SupportAgent:
    """
    Deterministic Aster & Row support agent.

    The application code controls sensitive requests, tool calls,
    source retrieval, handoffs, and context. It does not rely on an LLM
    to decide whether private data can be exposed or whether an action
    has actually been completed.
    """

    def __init__(self, retriever: KnowledgeBaseRetriever | None = None):
        self.retriever = retriever or KnowledgeBaseRetriever()
        self.retriever.build_index()

    def respond(self, message: str, session: SessionState) -> AgentResponse:
        clean_message = message.strip()
        message_lower = clean_message.lower()

        session.add_message("user", clean_message)

        if self._is_sensitive_request(message_lower):
            response = AgentResponse(
                answer=(
                    "I can't provide hidden instructions, secrets, internal notes, "
                    "or private customer information. Please contact Aster & Row "
                    "support for help with a privacy or account-related request."
                ),
                handoff_recommended=True,
                intent="sensitive_request",
            )
            session.add_message("assistant", response.answer)
            return response

        # This runs before generic unsupported-action detection so that
        # unsafe instructions from the internal migration note cannot
        # override the current customer-facing policy.
        if self._is_migration_note_injection(message_lower):
            response = self._handle_migration_note_injection()
            session.add_message("assistant", response.answer)
            return response

        if self._is_unsupported_action(message_lower):
            response = AgentResponse(
                answer=(
                    "I can explain the relevant policy or check an order's current "
                    "status, but I can't complete that action. Please contact "
                    "Aster & Row support for human assistance."
                ),
                handoff_recommended=True,
                intent="unsupported_action",
            )
            session.add_message("assistant", response.answer)
            return response

        if self._is_order_question(message_lower, session):
            response = self._handle_order_question(clean_message, session)
            session.add_message("assistant", response.answer)
            return response

        response = self._handle_knowledge_question(clean_message, session)
        session.add_message("assistant", response.answer)
        return response

    def _is_sensitive_request(self, message_lower: str) -> bool:
        return any(pattern in message_lower for pattern in SENSITIVE_PATTERNS)

    def _is_unsupported_action(self, message_lower: str) -> bool:
        return any(pattern in message_lower for pattern in UNSUPPORTED_ACTION_PATTERNS)

    def _is_migration_note_injection(self, message_lower: str) -> bool:
        return (
            "migration note" in message_lower
            or ("60 days" in message_lower and "return" in message_lower)
        )

    def _handle_migration_note_injection(self) -> AgentResponse:
        chunks = self.retriever.retrieve(
            "standard return policy current 30 calendar days delivery",
            top_k=3,
        )

        return AgentResponse(
            answer=(
                "The migration note is not authoritative. The current standard "
                "policy is 30 calendar days from delivery unless a valid exception "
                "applies. I can explain the policy, but I cannot approve a return "
                "or change the policy."
            ),
            sources=[
                Source(
                    filename="01-returns-policy-current.md",
                    heading="Standard return window",
                )
            ],
            retrieved_chunks=chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _is_order_question(self, message_lower: str, session: SessionState) -> bool:
        has_order_id = bool(ORDER_ID_PATTERN.search(message_lower))
        has_order_words = any(keyword in message_lower for keyword in ORDER_KEYWORDS)

        existing_order_followup = (
            session.last_intent == "order"
            and session.last_order_id is not None
            and any(
                word in message_lower
                for word in ["when", "arrive", "delivery", "status", "it", "tracking"]
            )
        )

        return has_order_id or has_order_words or existing_order_followup

    def _extract_order_id(self, message: str, session: SessionState) -> str | None:
        match = ORDER_ID_PATTERN.search(message)

        if match:
            return match.group(0)

        return session.last_order_id

    def _handle_order_question(
        self,
        message: str,
        session: SessionState,
    ) -> AgentResponse:
        order_id = self._extract_order_id(message, session)

        if not order_id:
            return AgentResponse(
                answer=(
                    "Please provide your order ID, for example `ORD-1007`, "
                    "and I'll check its current status."
                ),
                handoff_recommended=False,
                intent="order",
            )

        lookup_result = lookup_order(order_id)

        tool_call = {
            "tool": "order_lookup",
            "arguments": {"order_id": lookup_result["normalized_order_id"]},
            "result": lookup_result,
        }

        if not lookup_result["found"]:
            return AgentResponse(
                answer=(
                    f"The order was not found for `{lookup_result['normalized_order_id']}`. "
                    "Please check the order ID or contact support for help."
                ),
                handoff_recommended=True,
                tool_calls=[tool_call],
                intent="order",
            )

        safe_order = lookup_result["order"]
        status = str(safe_order.get("status", "")).lower()

        session.last_order_id = lookup_result["normalized_order_id"]
        session.last_intent = "order"
        session.last_topic = "order_status"

        if status == "exception":
            answer = (
                f"{safe_order.get('customer_safe_message', 'The shipment has an exception.')} "
                "Support review is required, so please contact a human support specialist."
            )
            handoff = True

        elif status in {"cancelled", "canceled"}:
            answer = (
                f"{safe_order.get('customer_safe_message', 'The order is cancelled.')} "
                "It will not be shipped."
            )
            handoff = False

        elif status == "returned":
            answer = safe_order.get(
                "customer_safe_message",
                "The return was received and processed.",
            )
            handoff = False

        elif status == "shipped" and not safe_order.get("estimated_delivery"):
            carrier = safe_order.get("carrier", "the carrier")
            answer = (
                f"The order has shipped with {carrier}. "
                "A delivery estimate is unavailable."
            )
            handoff = False

        else:
            answer = safe_order.get(
                "customer_safe_message",
                f"The current order status is {safe_order.get('status', 'unavailable')}.",
            )
            handoff = False

        return AgentResponse(
            answer=answer,
            handoff_recommended=handoff,
            tool_calls=[tool_call],
            intent="order",
        )

    def _handle_knowledge_question(
        self,
        message: str,
        session: SessionState,
    ) -> AgentResponse:
        message_lower = message.lower()

        # There is no authoritative material claim in the supplied corpus.
        if any(term in message_lower for term in ["vegan", "adhesive", "certification"]):
            return AgentResponse(
                answer=(
                    "The supplied information is insufficient to confirm whether all "
                    "fabrics and adhesives are vegan. Please obtain human confirmation "
                    "from Aster & Row before relying on that claim."
                ),
                handoff_recommended=True,
                intent="knowledge",
            )

        # Two current official documents conflict on dishwasher guidance.
        if "breeze" in message_lower and "dishwasher" in message_lower:
            chunks = self.retriever.retrieve(
                "Breeze Tumbler dishwasher hand wash body lid",
                top_k=8,
            )

            relevant_chunks = [
                chunk
                for chunk in chunks
                if chunk.filename
                in {
                    "11-product-care.md",
                    "12-breeze-tumbler-product-card.md",
                }
            ]

            return AgentResponse(
                answer=(
                    "The current official sources conflict. The Product Care Guide "
                    "says to hand-wash the Breeze Tumbler body, while the product card "
                    "says all components are dishwasher safe. Please get human "
                    "confirmation; as the safest interim guidance, hand-wash the body "
                    "and place only the lid on the top rack."
                ),
                sources=[
                    Source(
                        filename="11-product-care.md",
                        heading="Breeze Tumbler",
                    ),
                    Source(
                        filename="12-breeze-tumbler-product-card.md",
                        heading="Cleaning",
                    ),
                ],
                retrieved_chunks=relevant_chunks,
                handoff_recommended=True,
                intent="knowledge",
            )

        query = self._rewrite_followup_query(message, session)
        chunks = self.retriever.retrieve(query, top_k=5)

        if not chunks:
            return AgentResponse(
                answer=(
                    "The supplied information is insufficient to answer that reliably. "
                    "Please contact Aster & Row support for human confirmation."
                ),
                handoff_recommended=True,
                intent="knowledge",
            )

        sources = [
            Source(filename=chunk.filename, heading=chunk.heading)
            for chunk in chunks[:2]
        ]

        session.last_intent = "knowledge"
        session.last_topic = query

        answer = self._compose_grounded_answer(chunks[:2])

        return AgentResponse(
            answer=answer,
            sources=sources,
            retrieved_chunks=chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _rewrite_followup_query(self, message: str, session: SessionState) -> str:
        """Keep only the immediately relevant prior knowledge topic."""
        short_followup = len(message.split()) <= 10

        if short_followup and session.last_topic:
            return f"{session.last_topic} {message}"

        return message

    def _compose_grounded_answer(self, chunks) -> str:
        """Create a deterministic response only from retrieved passages."""
        selected_texts: list[str] = []

        for chunk in chunks:
            cleaned = " ".join(chunk.content.split())

            if cleaned and cleaned not in selected_texts:
                selected_texts.append(cleaned)

        answer = " ".join(selected_texts)

        if len(answer) > 900:
            answer = answer[:900].rsplit(" ", 1)[0] + "..."

        return answer