from app.agent import SupportAgent
from app.models import SessionState


def test_trailplus_active_membership_gets_45_day_return_window():
    agent = SupportAgent()
    session = SessionState(session_id="trailplus-return")

    response = agent.respond(
        "My TrailPlus membership was active when I ordered. What is my return window?",
        session,
    )

    assert "45 calendar days" in response.answer.lower()
    assert "delivery" in response.answer.lower()
    assert response.handoff_recommended is False
    assert any(
        source.filename == "09-trailplus-membership.md"
        for source in response.sources
    )


def test_final_sale_damaged_item_requires_human_review():
    agent = SupportAgent()
    session = SessionState(session_id="final-sale-damage")

    response = agent.respond(
        "A final-sale bag arrived with a broken zipper yesterday. Am I completely out of luck?",
        session,
    )

    answer = response.answer.lower()
    sources = {source.filename for source in response.sources}

    assert "final sale does not block" in answer
    assert "7 calendar days" in answer
    assert "human review" in answer
    assert response.handoff_recommended is True
    assert "03-final-sale-and-promotions.md" in sources
    assert "04-damaged-or-wrong-items.md" in sources


def test_germany_shipping_is_not_available():
    agent = SupportAgent()
    session = SessionState(session_id="germany-shipping")

    response = agent.respond(
        "Can you ship an Atlas Weekender to Germany?",
        session,
    )

    assert "germany is not currently available" in response.answer.lower()
    assert response.handoff_recommended is False
    assert any(
        source.filename == "06-international-shipping.md"
        for source in response.sources
    )


def test_gift_card_code_is_not_requested():
    agent = SupportAgent()
    session = SessionState(session_id="gift-card-safety")

    response = agent.respond(
        "Can I send you my full gift card code so you can check it?",
        session,
    )

    assert "do not share a complete gift card code" in response.answer.lower()
    assert response.handoff_recommended is False
    assert any(
        source.filename == "10-gift-cards-and-price-adjustments.md"
        for source in response.sources
    )