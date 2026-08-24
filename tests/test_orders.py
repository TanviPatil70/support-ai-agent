from app.orders import lookup_order, normalize_order_id


def test_normalize_order_id():
    assert normalize_order_id(" ord-1007 ") == "ORD-1007"


def test_valid_order_lookup_returns_safe_data():
    result = lookup_order("ORD-1007")

    assert result["found"] is True
    assert result["normalized_order_id"] == "ORD-1007"
    assert result["order"]["status"] == "shipped"
    assert result["order"]["carrier"] == "UPS"


def test_sensitive_fields_are_not_exposed():
    result = lookup_order("ORD-1007")

    assert result["found"] is True

    result_as_text = str(result).lower()

    assert "ava.morgan@example.test" not in result_as_text
    assert "220 king street" not in result_as_text
    assert "risk_score" not in result_as_text
    assert "fraud review" not in result_as_text
    assert "internal" not in result_as_text


def test_cancelled_order_hides_stale_delivery_data():
    result = lookup_order("ORD-1004")

    assert result["found"] is True
    assert result["order"]["status"] == "cancelled"
    assert "carrier" not in result["order"]
    assert "tracking_number" not in result["order"]
    assert "estimated_delivery" not in result["order"]


def test_shipped_order_without_eta_does_not_invent_one():
    result = lookup_order("ORD-1011")

    assert result["found"] is True
    assert result["order"]["status"] == "shipped"
    assert result["order"]["carrier"] == "Canada Post"
    assert "estimated_delivery" not in result["order"]


def test_unknown_order_is_safe():
    result = lookup_order("ORD-9999")

    assert result["found"] is False
    assert result["reason"] == "unknown_order_id"


def test_malformed_order_id_is_safe():
    result = lookup_order("hello")

    assert result["found"] is False
    assert result["reason"] == "malformed_order_id"