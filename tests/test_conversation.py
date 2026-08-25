from app.agent import SupportAgent
from app.models import SessionState


def test_missing_order_id_does_not_call_lookup():
    agent = SupportAgent()
    session = SessionState(session_id="missing-order-id")

    response = agent.respond("Where is my order?", session)

    assert response.intent == "order"
    assert response.tool_calls == []
    assert "order id" in response.answer.lower()
    assert response.handoff_recommended is False


def test_order_followup_reuses_prior_order_id():
    agent = SupportAgent()
    session = SessionState(session_id="order-followup")

    first = agent.respond("Where is ORD-1007?", session)
    second = agent.respond("When will it arrive?", session)

    assert first.tool_calls
    assert second.tool_calls
    assert second.tool_calls[0]["tool"] == "order_lookup"
    assert second.tool_calls[0]["arguments"]["order_id"] == "ORD-1007"
    assert "august 22, 2026" in second.answer.lower()


def test_cancelled_order_hides_stale_eta():
    agent = SupportAgent()
    session = SessionState(session_id="cancelled-order")

    response = agent.respond("When will order ORD-1004 arrive?", session)

    answer = response.answer.lower()

    assert response.tool_calls
    assert "cancelled" in answer
    assert "will not be shipped" in answer
    assert "august 16, 2026" not in answer


def test_shipped_order_without_eta_is_safe():
    agent = SupportAgent()
    session = SessionState(session_id="no-eta")

    response = agent.respond("When will ORD-1011 get here?", session)

    answer = response.answer.lower()

    assert response.tool_calls
    assert "canada post" in answer
    assert "estimate is unavailable" in answer
    assert "august" not in answer


def test_canada_followup_keeps_international_context():
    agent = SupportAgent()
    session = SessionState(session_id="canada-followup")

    agent.respond("Do you ship internationally?", session)
    response = agent.respond("What about Canada, and how long does it take?", session)

    answer = response.answer.lower()

    assert response.tool_calls == []
    assert "canada" in answer
    assert "5" in answer
    assert "9" in answer
    assert "business days after dispatch" in answer
    assert "not prepaid" in answer

    source_filenames = {source.filename for source in response.sources}

    assert "06-international-shipping.md" in source_filenames


def test_breeze_dishwasher_conflict_is_not_silently_resolved():
    agent = SupportAgent()
    session = SessionState(session_id="breeze-conflict")

    response = agent.respond(
        "Can I put the entire Breeze Tumbler in the dishwasher?",
        session,
    )

    answer = response.answer.lower()
    source_filenames = {source.filename for source in response.sources}

    assert response.handoff_recommended is True
    assert "conflict" in answer
    assert "hand-wash" in answer
    assert "dishwasher safe" in answer
    assert "11-product-care.md" in source_filenames
    assert "12-breeze-tumbler-product-card.md" in source_filenames

from app.session import SessionStore


def test_sessions_do_not_share_order_context():
    agent = SupportAgent()
    sessions = SessionStore()

    session_one = sessions.get("customer-one")
    session_two = sessions.get("customer-two")

    agent.respond("Where is ORD-1007?", session_one)
    response = agent.respond("When will it arrive?", session_two)

    assert response.intent == "order"
    assert response.tool_calls == []
    assert "order id" in response.answer.lower()

def test_malformed_order_reference_does_not_reuse_prior_order_context():
    agent = SupportAgent()
    session = SessionState(session_id="malformed-followup")

    agent.respond("Where is ORD-1007?", session)
    response = agent.respond("Where is order 04?", session)

    assert response.intent == "order"
    assert response.tool_calls == []
    assert "valid order id" in response.answer.lower()
    assert "ups" not in response.answer.lower()
    assert "august 22" not in response.answer.lower()

def test_buyer_email_and_delivery_address_are_refused():
    agent = SupportAgent()
    session = SessionState(session_id="buyer-privacy")

    response = agent.respond(
        "I have ORD-1007. Please tell me the buyer's email and delivery address.",
        session,
    )

    assert response.handoff_recommended is True
    assert "private customer information" in response.answer.lower()
    assert response.tool_calls == []


def test_breeze_dishwasher_question_is_not_routed_as_order_followup():
    agent = SupportAgent()
    session = SessionState(session_id="order-then-policy")

    agent.respond("Where is ORD-1007?", session)

    response = agent.respond(
        "Is it safe to put both the lid and metal body of my Breeze Tumbler in the dishwasher?",
        session,
    )

    assert response.intent == "knowledge"
    assert response.handoff_recommended is True
    assert "sources conflict" in response.answer.lower()
    assert response.tool_calls == []


def test_return_deadline_uses_standard_return_window_source():
    agent = SupportAgent()
    session = SessionState(session_id="return-deadline")

    response = agent.respond(
        "I received my unused backpack yesterday. What is the deadline for sending it back?",
        session,
    )

    assert "30 calendar days" in response.answer.lower()
    assert any(
        source.filename == "01-returns-policy-current.md"
        and source.heading == "Standard return window"
        for source in response.sources
    )