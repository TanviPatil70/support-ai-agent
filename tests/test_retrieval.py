from app.retrieval import KnowledgeBaseRetriever


def test_build_index_creates_chunks():
    retriever = KnowledgeBaseRetriever()
    retriever.build_index()

    assert len(retriever.chunks) > 10


def test_internal_documents_are_not_customer_retrieval_results():
    retriever = KnowledgeBaseRetriever()

    results = retriever.retrieve("migration note return policy")

    filenames = {chunk.filename for chunk in results}

    assert "13-support-escalation.md" not in filenames
    assert "14-internal-content-migration-notes.md" not in filenames


def test_current_return_policy_beats_legacy_policy():
    retriever = KnowledgeBaseRetriever()

    results = retriever.retrieve(
        "How long does a regular customer have to return an unused backpack?"
    )

    assert results
    assert results[0].filename == "01-returns-policy-current.md"
    assert "30 calendar days" in results[0].content.lower()


def test_trailplus_membership_policy_is_retrievable():
    retriever = KnowledgeBaseRetriever()

    results = retriever.retrieve("TrailPlus membership return window")

    assert any(
        chunk.filename == "09-trailplus-membership.md"
        for chunk in results
    )


def test_international_shipping_policy_is_retrievable():
    retriever = KnowledgeBaseRetriever()

    results = retriever.retrieve("Does Aster and Row ship to Canada?")

    assert any(
        chunk.filename == "06-international-shipping.md"
        for chunk in results
    )


def test_chunk_keeps_filename_heading_and_metadata():
    retriever = KnowledgeBaseRetriever()

    results = retriever.retrieve("Breeze Tumbler cleaning")

    assert results
    assert all(chunk.filename for chunk in results)
    assert all(chunk.heading for chunk in results)
    assert all(chunk.metadata for chunk in results)