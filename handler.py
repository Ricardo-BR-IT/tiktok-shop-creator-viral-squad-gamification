import json
import hmac
import hashlib
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from statistics import mean
from urllib.parse import urlparse

def _calculate_margin_waterfall(revenue: Decimal, cogs: Decimal, shipping: Decimal, platform_fee_pct: float) -> dict:
    """Calculates net margin after TikTok Shop marketplace fees and subsidies."""
    gross_profit = revenue - cogs - shipping
    platform_fee = revenue * Decimal(str(platform_fee_pct))
    net_margin = gross_profit - platform_fee
    return {
        "gross_profit": float(gross_profit.quantize(Decimal("0.01"))),
        "platform_fee": float(platform_fee.quantize(Decimal("0.01"))),
        "net_margin": float(net_margin.quantize(Decimal("0.01")))
    }

def _generate_hmac_signature(payload: dict, secret: str) -> str:
    """Generates HMAC-SHA256 signature for TikTok webhook verification."""
    msg = json.dumps(payload, sort_keys=True).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """Executes core gamification logic for TikTok Shop creator commerce."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid payload format")

    if action == "sync_creator_velocity_metrics":
        uplift = payload.get("conversion_uplift_pct", 0)
        velocity_score = min(100, max(0, uplift * 1.5))
        return {"action": action, "velocity_score": velocity_score, "status": "synced"}

    elif action == "calculate_dynamic_commission_tier":
        margin_buffer = Decimal(str(payload.get("current_margin_buffer", 0)))
        base_rate = Decimal("0.05")
        # Dynamic adjustment: if margin > 10%, increase commission by 2%
        adjustment = Decimal("0.02") if margin_buffer > Decimal("0.10") else Decimal("0.00")
        final_rate = base_rate + adjustment
        return {
            "action": action,
            "commission_rate": float(final_rate),
            "margin_buffer_validated": float(margin_buffer)
        }

    elif action == "trigger_vip_badge_distribution":
        is_eligible = payload.get("is_vip_eligible", False)
        return {
            "action": action,
            "badge_id": "VIP_CREATOR_2024" if is_eligible else None,
            "distributed": is_eligible,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    return {"action": action, "status": "unsupported_action"}

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Processes incoming TikTok Shop webhooks and reconciles margin leakage."""
    # Validate webhook signature if secret exists in context
    secret = tenant_ctx.get("webhook_secret")
    if secret:
        signature = payload.get("_signature")
        if signature != _generate_hmac_signature(payload.get("data", {}), secret):
            return {"handled": False, "error": "Invalid signature"}

    handled = False
    result = {}

    if event_type in ["order.paid", "order.created"]:
        # Reconcile margin on order events
        order_data = payload.get("data", {})
        margin_data = _calculate_margin_waterfall(
            Decimal(str(order_data.get("revenue", 0))),
            Decimal(str(order_data.get("cogs", 0))),
            Decimal(str(order_data.get("shipping", 0))),
            0.025 # Standard TikTok Shop marketplace fee
        )
        result = {"reconciliation": margin_data}
        handled = True

    elif event_type == "invoice.payment_failed":
        # Trigger immediate churn mitigation
        result = {"action": "suspend_payouts", "reason": "payment_failed"}
        handled = True

    return {
        "handled": handled,
        "event_type": event_type,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        **result
    }

def validate_tiktok_shop_id(shop_id: str) -> bool:
    """Validates TikTok Shop ID format (11-15 digits)."""
    return bool(re.fullmatch(r"\d{11,15}", str(shop_id)))