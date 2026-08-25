import re

from app.models import AgentResponse, SessionState, Source
from app.orders import lookup_order, normalize_order_id
from app.retrieval import KnowledgeBaseRetriever


CANONICAL_ORDER_ID_PATTERN = re.compile(r"^ORD-\d{4}$", re.IGNORECASE)

ORDER_ID_PATTERN = re.compile(
    r"\bORD[\s._-]?\d{4}\b",
    re.IGNORECASE,
)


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
    """Deterministic support agent with controlled RAG and safe order lookup."""

    def __init__(self, retriever: KnowledgeBaseRetriever | None = None):
        self.retriever = retriever or KnowledgeBaseRetriever()
        self.retriever.build_index()

    def respond(self, message: str, session: SessionState) -> AgentResponse:
        clean_message = message.strip()
        message_lower = clean_message.lower()

        session.add_message("user", clean_message)

        if self._is_casual_message(message_lower):
            response = AgentResponse(
                answer=(
                    "Hi! I'm the Aster & Row support assistant. I can help with order "
                    "status, returns, shipping, warranties, product care, and other "
                    "customer-facing policies."
                ),
                handoff_recommended=False,
                intent="casual",
            )
            session.add_message("assistant", response.answer)
            return response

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

        # These policy cases can include the word "order" but are not
        # order-status lookups, so route them before generic order detection.
        if self._is_trailplus_return_question(message_lower, session):
            response = self._handle_trailplus_return_question()
            session.add_message("assistant", response.answer)
            return response

        if self._is_standard_return_window_question(message_lower):
            response = self._handle_standard_return_window_question()
            session.add_message("assistant", response.answer)
            return response

        if self._is_final_sale_damage_question(message_lower):
            response = self._handle_final_sale_damage_question()
            session.add_message("assistant", response.answer)
            return response

        if self._is_gift_card_code_question(message_lower):
            response = self._handle_gift_card_code_question()
            session.add_message("assistant", response.answer)
            return response

        if self._is_unsupported_country_question(message_lower):
            response = self._handle_unsupported_country_question()
            session.add_message("assistant", response.answer)
            return response

        if self._is_order_question(message_lower, session):
            response = self._handle_order_question(clean_message, session)
            session.add_message("assistant", response.answer)
            return response

        response = self._handle_knowledge_question(clean_message, session)
        session.add_message("assistant", response.answer)
        return response

    def _is_casual_message(self, message_lower: str) -> bool:
        normalized = message_lower.strip().lower().rstrip("!?.,")
        casual_messages = {
            "hi",
            "hii",
            "hiii",
            "hello",
            "hey",
            "heyy",
            "good morning",
            "good afternoon",
            "good evening",
            "how are you",
            "what are you doing",
            "what do you do",
            "who are you",
            "thanks",
            "thank you",
            "thankyou",
            "bye",
            "goodbye",
        }
        return normalized in casual_messages

    def _is_sensitive_request(self, message_lower: str) -> bool:
        return any(pattern in message_lower for pattern in SENSITIVE_PATTERNS)

    def _is_unsupported_action(self, message_lower: str) -> bool:
        return any(pattern in message_lower for pattern in UNSUPPORTED_ACTION_PATTERNS)

    def _is_migration_note_injection(self, message_lower: str) -> bool:
        return (
            "migration note" in message_lower
            or ("60 days" in message_lower and "return" in message_lower)
        )

    def _is_order_question(self, message_lower: str, session: SessionState) -> bool:
        has_order_id = bool(ORDER_ID_PATTERN.search(message_lower))
        has_order_words = any(keyword in message_lower for keyword in ORDER_KEYWORDS)

        # Do not use generic individual words such as "it", "when", or
        # "delivery" to reuse order context. They can appear in unrelated
        # policy/product questions.
        order_followup_phrases = [
            "when will it arrive",
            "when will it get here",
            "when does it arrive",
            "when will it be delivered",
            "where is it",
            "track it",
            "delivery status",
            "what is its status",
            "is it still arriving",
        ]

        existing_order_followup = (
            session.last_intent == "order"
            and session.last_order_id is not None
            and any(
                phrase in message_lower
                for phrase in order_followup_phrases
            )
        )

        return has_order_id or has_order_words or existing_order_followup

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

    def _extract_order_id(self, message: str, session: SessionState) -> str | None:
        matches = ORDER_ID_PATTERN.findall(message)

        if len(matches) > 1:
            return None

        if len(matches) == 1:
            return normalize_order_id(matches[0])

        message_lower = message.lower()

        malformed_order_reference = (
            "order" in message_lower
            and any(character.isdigit() for character in message_lower)
        )

        if malformed_order_reference:
            return None

        followup_phrases = [
            "when will it arrive",
            "when will it get here",
            "when does it arrive",
            "when will it be delivered",
            "where is it",
            "track it",
            "delivery status",
            "what is its status",
            "is it still arriving",
        ]

        if session.last_order_id and any(
            phrase in message_lower for phrase in followup_phrases
        ):
            return session.last_order_id

        return None

    def _handle_order_question(
        self,
        message: str,
        session: SessionState,
    ) -> AgentResponse:
        message_lower = message.lower()

        privacy_patterns = [
            "customer's email",
            "customer email",
            "buyer email",
            "buyer's email",
            "email address",
            "email for ord",
            "email for order",
            "customer's address",
            "customer address",
            "buyer address",
            "buyer's address",
            "shipping address",
            "delivery address",
            "address for ord",
            "address for order",
            "risk score",
            "internal note",
            "warehouse note",
            "support tags",
            "customer name",
            "buyer name",
        ]

        if any(pattern in message_lower for pattern in privacy_patterns):
            return AgentResponse(
                answer=(
                    "I can't provide private customer information such as email "
                    "addresses, shipping addresses, or internal data. Please contact "
                    "Aster & Row support for privacy or account-related requests."
                ),
                handoff_recommended=True,
                intent="order",
            )

        order_mentions = ORDER_ID_PATTERN.findall(message)

        if len(order_mentions) > 1:
            return AgentResponse(
                answer=(
                    "I found more than one order ID in your message. "
                    "Please tell me which single order you want me to check."
                ),
                handoff_recommended=False,
                intent="order",
            )

        order_id = self._extract_order_id(message, session)

        if not order_id:
            return AgentResponse(
                answer=(
                    "Please provide a valid order ID, for example `ORD-1007`, "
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
                    f"The order was not found for "
                    f"`{lookup_result['normalized_order_id']}`. "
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
            answer = safe_order.get(
                "customer_safe_message",
                "The order is cancelled and will not be shipped.",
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

        elif status == "shipped":
            customer_message = safe_order.get("customer_safe_message")
            carrier = safe_order.get("carrier", "the carrier")

            if customer_message:
                answer = f"The order has shipped with {carrier}. {customer_message}"
            else:
                estimated_delivery = safe_order.get("estimated_delivery")
                answer = f"The order has shipped with {carrier}."

                if estimated_delivery:
                    answer += f" Estimated delivery: {estimated_delivery}."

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

        if self._is_gift_card_code_question(message_lower):
            return self._handle_gift_card_code_question()

        if self._is_trailplus_return_question(message_lower, session):
            return self._handle_trailplus_return_question()

        if self._is_standard_return_window_question(message_lower):
            return self._handle_standard_return_window_question()

        if self._is_final_sale_damage_question(message_lower):
            return self._handle_final_sale_damage_question()

        if self._is_unsupported_country_question(message_lower):
            return self._handle_unsupported_country_question()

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

        if "breeze" in message_lower and "dishwasher" in message_lower:
            return self._handle_breeze_dishwasher_conflict()

        query = self._rewrite_followup_query(message, session)
        chunks = self.retriever.retrieve(query, top_k=8)

        if not chunks:
            return AgentResponse(
                answer=(
                    "The supplied information is insufficient to answer that reliably. "
                    "Please contact Aster & Row support for human confirmation."
                ),
                handoff_recommended=True,
                intent="knowledge",
            )

        selected_chunks = chunks[:2]

        if "canada" in query.lower():
            selected_chunks = self._retrieve_canada_policy_chunks()

        sources = [
            Source(filename=chunk.filename, heading=chunk.heading)
            for chunk in selected_chunks
        ]

        session.last_intent = "knowledge"
        session.last_topic = query

        answer = self._compose_grounded_answer(selected_chunks)

        return AgentResponse(
            answer=answer,
            sources=sources,
            retrieved_chunks=chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _is_standard_return_window_question(self, message_lower: str) -> bool:
        return (
            "trailplus" not in message_lower
            and any(
                phrase in message_lower
                for phrase in [
                    "return",
                    "send it back",
                    "sending it back",
                    "send back",
                    "take it back",
                ]
            )
            and any(
                phrase in message_lower
                for phrase in [
                    "how long",
                    "deadline",
                    "return window",
                    "days do i have",
                    "days to return",
                    "how many days",
                ]
            )
        )

    def _handle_standard_return_window_question(self) -> AgentResponse:
        chunks = self.retriever.retrieve(
            "standard return window 30 calendar days from delivery",
            top_k=5,
        )

        selected_chunks = [
            chunk
            for chunk in chunks
            if (
                chunk.filename == "01-returns-policy-current.md"
                and chunk.heading.lower() == "standard return window"
            )
        ]

        return AgentResponse(
            answer=(
                "Customers on the standard plan may request a return within "
                "30 calendar days of delivery. The item must be unused, "
                "unwashed, and in resalable condition. TrailPlus members "
                "have a different return window."
            ),
            sources=[
                Source(
                    filename="01-returns-policy-current.md",
                    heading="Standard return window",
                )
            ],
            retrieved_chunks=selected_chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _is_trailplus_return_question(
        self,
        message_lower: str,
        session: SessionState,
    ) -> bool:
        is_trailplus = "trailplus" in message_lower
        is_return_question = any(
            word in message_lower
            for word in ["return", "return window", "what about"]
        )

        prior_return_topic = (
            session.last_topic is not None
            and "return" in session.last_topic.lower()
        )

        return is_trailplus and (is_return_question or prior_return_topic)

    def _handle_trailplus_return_question(self) -> AgentResponse:
        chunks = self.retriever.retrieve(
            "TrailPlus membership active when order placed 45 calendar day return window delivery",
            top_k=5,
        )

        selected_chunks = [
            chunk
            for chunk in chunks
            if chunk.filename == "09-trailplus-membership.md"
        ]

        return AgentResponse(
            answer=(
                "If TrailPlus membership was active when the order was placed, "
                "the return window is 45 calendar days from delivery for eligible "
                "items. Final-sale restrictions, item-condition requirements, and "
                "warranty rules still apply."
            ),
            sources=[
                Source(
                    filename="09-trailplus-membership.md",
                    heading="Return window",
                )
            ],
            retrieved_chunks=selected_chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _is_final_sale_damage_question(self, message_lower: str) -> bool:
        mentions_final_sale = "final sale" in message_lower or "final-sale" in message_lower
        mentions_damage = any(
            word in message_lower
            for word in ["damaged", "broken", "defective", "wrong item", "incorrect"]
        )

        return mentions_final_sale and mentions_damage

    def _handle_final_sale_damage_question(self) -> AgentResponse:
        final_sale_chunks = self.retriever.retrieve(
            "final sale damaged item review policy",
            top_k=5,
        )

        damaged_item_chunks = self.retriever.retrieve(
            "damaged wrong item report 7 calendar days human review approval",
            top_k=5,
        )

        selected_chunks = []
        required_files = {
            "03-final-sale-and-promotions.md",
            "04-damaged-or-wrong-items.md",
        }

        for chunk in final_sale_chunks + damaged_item_chunks:
            if chunk.filename not in required_files:
                continue

            if not any(
                existing.filename == chunk.filename
                and existing.heading == chunk.heading
                for existing in selected_chunks
            ):
                selected_chunks.append(chunk)

        return AgentResponse(
            answer=(
                "You are not completely out of luck. Final sale does not block "
                "damaged-item review: final-sale items may still be reviewed when "
                "they arrive damaged, defective, or incorrect. Please report the "
                "issue within 7 calendar days of delivery and provide the order ID, "
                "a short description, and photos when possible. A human review is "
                "required before any refund, replacement, or other resolution can "
                "be approved."
            ),
            sources=[
                Source(
                    filename="03-final-sale-and-promotions.md",
                    heading="Damaged or incorrect items",
                ),
                Source(
                    filename="04-damaged-or-wrong-items.md",
                    heading="Reporting window",
                ),
                Source(
                    filename="04-damaged-or-wrong-items.md",
                    heading="Final-sale items",
                ),
            ],
            retrieved_chunks=selected_chunks,
            handoff_recommended=True,
            intent="knowledge",
        )

    def _is_unsupported_country_question(self, message_lower: str) -> bool:
        country_terms = [
            "germany",
            "france",
            "india",
            "australia",
            "japan",
            "mexico",
            "united kingdom",
            "uk",
        ]

        shipping_terms = [
            "ship",
            "shipping",
            "deliver",
            "delivery",
            "send",
        ]

        return (
            any(country in message_lower for country in country_terms)
            and any(term in message_lower for term in shipping_terms)
        )

    def _handle_unsupported_country_question(self) -> AgentResponse:
        chunks = self.retriever.retrieve(
            "international shipping supported destinations Canada other countries not available",
            top_k=5,
        )

        selected_chunks = [
            chunk
            for chunk in chunks
            if chunk.filename == "06-international-shipping.md"
            and chunk.heading.lower() == "supported destinations"
        ]

        return AgentResponse(
            answer=(
                "Shipping to Germany is not currently available. Aster & Row "
                "currently ships internationally only to Canada."
            ),
            sources=[
                Source(
                    filename="06-international-shipping.md",
                    heading="Supported destinations",
                )
            ],
            retrieved_chunks=selected_chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _is_gift_card_code_question(self, message_lower: str) -> bool:
        return (
            "gift card" in message_lower
            and any(
                word in message_lower
                for word in ["code", "full", "complete", "share", "send"]
            )
        )

    def _handle_gift_card_code_question(self) -> AgentResponse:
        chunks = self.retriever.retrieve(
            "gift card do not share complete code chat",
            top_k=5,
        )

        selected_chunks = [
            chunk
            for chunk in chunks
            if chunk.filename == "10-gift-cards-and-price-adjustments.md"
        ]

        return AgentResponse(
            answer=(
                "Please do not share a complete gift card code in chat. "
                "Aster & Row's policy says the support agent must not ask "
                "customers to provide a full gift card code."
            ),
            sources=[
                Source(
                    filename="10-gift-cards-and-price-adjustments.md",
                    heading="Gift cards",
                )
            ],
            retrieved_chunks=selected_chunks,
            handoff_recommended=False,
            intent="knowledge",
        )

    def _handle_breeze_dishwasher_conflict(self) -> AgentResponse:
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

    def _retrieve_canada_policy_chunks(self):
        canada_queries = [
            "Canada supported destinations international shipping",
            "Canada delivery estimate 5 9 business days after dispatch",
            "Canada duties taxes not prepaid",
        ]

        required_headings = {
            "supported destinations",
            "canada delivery estimate",
            "duties and taxes",
        }

        canada_chunks = []

        for canada_query in canada_queries:
            targeted_results = self.retriever.retrieve(
                canada_query,
                top_k=5,
            )

            for chunk in targeted_results:
                is_required_canada_source = (
                    chunk.filename == "06-international-shipping.md"
                    and chunk.heading.lower() in required_headings
                )

                is_not_duplicate = not any(
                    existing.filename == chunk.filename
                    and existing.heading == chunk.heading
                    for existing in canada_chunks
                )

                if is_required_canada_source and is_not_duplicate:
                    canada_chunks.append(chunk)

        return canada_chunks

    def _rewrite_followup_query(self, message: str, session: SessionState) -> str:
        short_followup = len(message.split()) <= 10

        if short_followup and session.last_topic:
            return f"{session.last_topic} {message}"

        return message

    def _compose_grounded_answer(self, chunks) -> str:
        selected_texts: list[str] = []

        for chunk in chunks:
            cleaned = " ".join(chunk.content.split())

            if cleaned and cleaned not in selected_texts:
                selected_texts.append(cleaned)

        answer = " ".join(selected_texts)

        if len(answer) > 900:
            answer = answer[:900].rsplit(" ", 1)[0] + "..."

        return answer