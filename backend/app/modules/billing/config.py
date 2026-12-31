"""Billing settings. Every secret comes from the environment; an empty one means "not configured"."""

from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BillingSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    # Number of cycles a Razorpay subscription is created for (Razorpay requires a finite count).
    razorpay_total_count_monthly: int = 120
    razorpay_total_count_yearly: int = 10

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_webhook_tolerance_seconds: int = 300

    # App ID and secret key from the Cashfree dashboard. The same secret signs the webhooks.
    cashfree_app_id: str = ""
    cashfree_secret_key: str = ""
    cashfree_environment: Literal["sandbox", "production"] = "sandbox"

    billing_default_provider: str = "razorpay"
    billing_grace_days: int = Field(default=3, ge=0)
    billing_http_timeout_seconds: float = 15.0
    ai_monthly_budget_usd: Decimal = Decimal("30")
    frontend_url: str = "http://localhost:3000"


billing_settings = BillingSettings()
