from app.modules.billing.providers.base import PaymentProvider
from app.modules.billing.providers.cashfree import CashfreeProvider
from app.modules.billing.providers.razorpay import RazorpayProvider
from app.modules.billing.providers.stripe import StripeProvider

PROVIDERS: dict[str, PaymentProvider] = {p.name: p for p in (CashfreeProvider(), RazorpayProvider(), StripeProvider())}


def get_provider(name: str) -> PaymentProvider:
    return PROVIDERS[name]
