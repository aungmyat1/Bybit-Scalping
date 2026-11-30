from bybit_ai_exec.cli import redact_for_report
def test_redacts_account_ids_but_preserves_order_ids():
    safe=redact_for_report({"userID":605224320,"parentUid":246028576,"id":"api-key-id",
                            "orderId":"order-123","orderLinkId":"client-456"})
    assert safe["userID"]=="[REDACTED]" and safe["parentUid"]=="[REDACTED]"
    assert safe["id"]=="api-key-id" and safe["orderId"]=="order-123"
