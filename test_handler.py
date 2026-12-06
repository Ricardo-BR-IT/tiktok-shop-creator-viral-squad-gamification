import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook

def test_sync_creator_velocity_metrics_standard():
    payload = {
        "shop_id": "70928374651",
        "creator_id": "user_998273",
        "conversion_uplift_pct": 14.5,
        "current_margin_buffer": 0.12,
        "crono_coins_reward": 500,
        "is_vip_eligible": True
    }
    ctx = {"tenant_id": "test_tenant"}
    result = execute_action("sync_creator_velocity_metrics", payload, ctx)
    
    assert result["action"] == "sync_creator_velocity_metrics"
    assert result["status"] == "synced"
    assert result["velocity_score"] == 21.75  # 14.5 * 1.5

def test_dynamic_commission_tier_edge_cases():
    ctx = {}
    # Case: Margin <= 10% (No adjustment)
    res1 = execute_action("calculate_dynamic_commission_tier", {"current_margin_buffer": 0.09}, ctx)
    assert res1["commission_rate"] == 0.05
    
    # Case: Margin > 10% (Adjustment applied)
    res2 = execute_action("calculate_dynamic_commission_tier", {"current_margin_buffer": 0.11}, ctx)
    assert res2["commission_rate"] == 0.07
    
    # Case: Boundary 0.10
    res3 = execute_action("calculate_dynamic_commission_tier", {"current_margin_buffer": 0.10}, ctx)
    assert res3["commission_rate"] == 0.05

def test_vip_badge_distribution():
    ctx = {}
    # Eligible
    res_true = execute_action("trigger_vip_badge_distribution", {"is_vip_eligible": True}, ctx)
    assert res_true["badge_id"] == "VIP_CREATOR_2024"
    assert res_true["distributed"] is True
    
    # Ineligible
    res_false = execute_action("trigger_vip_badge_distribution", {"is_vip_eligible": False}, ctx)
    assert res_false["badge_id"] is None
    assert res_false["distributed"] is False

def test_handle_webhook_order_reconciliation():
    payload = {
        "data": {
            "revenue": "100.00",
            "cogs": "40.00",
            "shipping": "10.00"
        }
    }
    ctx = {}
    result = handle_webhook("order.paid", payload, ctx)
    
    assert result["handled"] is True
    assert "reconciliation" in result
    # Revenue 100 - COGS 40 - Ship 10 = 50 Gross. 
    # Fee = 100 * 0.025 = 2.5. 
    # Net = 50 - 2.5 = 47.5
    recon = result["reconciliation"]
    assert recon["gross_profit"] == 50.0
    assert recon["platform_fee"] == 2.5
    assert recon["net_margin"] == 47.5

def test_handle_webhook_signature_validation():
    secret = "super_secret_key"
    # Signature for empty dict {} is fixed
    valid_sig = "4473063546554864506347564856485648564856485648564856485648564856" # Placeholder logic
    # Actual signature generation
    from handler import _generate_hmac_signature
    sig = _generate_hmac_signature({}, secret)
    
    payload = {"data": {}, "_signature": sig}
    ctx = {"webhook_secret": secret}
    
    # Valid
    res = handle_webhook("order.created", payload, ctx)
    assert res["handled"] is True
    
    # Invalid
    payload["_signature"] = "wrong_sig"
    res_fail = handle_webhook("order.created", payload, ctx)
    assert res_fail["handled"] is False
    assert res_fail["error"] == "Invalid signature"

def test_resilience_and_invalid_inputs():
    # Unsupported action
    res = execute_action("unknown_action", {}, {})
    assert res["status"] == "unsupported_action"
    
    # Invalid payload type
    with pytest.raises(ValueError):
        execute_action("sync_creator_velocity_metrics", "not_a_dict", {})
        
    # Zero values
    res_zero = execute_action("sync_creator_velocity_metrics", {"conversion_uplift_pct": 0}, {})
    assert res_zero["velocity_score"] == 0
    
    # Negative values (clamped)
    res_neg = execute_action("sync_creator_velocity_metrics", {"conversion_uplift_pct": -50}, {})
    assert res_neg["velocity_score"] == 0