"""Provider-independent payment interface. Business code never sees a provider's own field names."""

import hashlib
import hmac
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.modules.billing.config import billing_settings


class ProviderError(Exception):
    """`definite` is True when the provider clearly refused, False when the outcome is unknown."""

    def __init__(self, message: str, *, definite: bool, status: int | None = None):
        super().__init__(message)
        self.definite = definite
        self.status = status


class Unsupported(ProviderError):
    """The provider has no such feature. The message is written for the person."""

    def __init__(self, message: str):
        super().__init__(message, definite=True)


class NotConfigured(Exception):
    pass


class SignatureError(Exception):
    pass


@dataclass
class CheckoutResult:
    client_payload: dict[str, Any]
    subscription_id: str | None = None
    session_id: str | None = None
    expires_at: datetime | None = None


@dataclass
class ProviderPayment:
    id: str
    refund_ref: str | None
    amount_minor: int
    currency: str
    status: str  # paid | failed
    paid_at: datetime | None = None


@dataclass
class ProviderSubscription:
    id: str
    status: str
    plan_ref: str | None
    quantity: int
    period_start: datetime | None = None
    period_end: datetime | None = None
    cancel_at_period_end: bool | None = None  # None: the provider does not say
    reference: str | None = None  # our own subscription id, echoed back
    change_waiting: bool = False  # the provider holds a change it has not applied yet
    ended_by_customer: bool = False  # ended at the bank or by an expired card: the paid time is still theirs


@dataclass
class ProviderRefund:
    id: str
    status: str  # processing | succeeded | failed
    amount_minor: int
    currency: str
    payment_ref: str | None = None
    reference: str | None = None


@dataclass
class ProviderEvent:
    id: str
    type: str
    subscription_id: str | None = None
    payments: list[ProviderPayment] = field(default_factory=list)
    invoice_ids: list[str] = field(default_factory=list)
    refund: ProviderRefund | None = None
    card_session_id: str | None = None  # a finished "update card" page
    card_reference: str | None = None

    @property
    def relevant(self) -> bool:
        return bool(self.subscription_id or self.refund or self.card_session_id)


def ts(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


def hmac_hex(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def same(expected: str, given: str) -> bool:
    return hmac.compare_digest(expected.encode(), given.encode())


class PaymentProvider(ABC):
    name: str
    # Tests replace this with an httpx.MockTransport. Production leaves it None.
    transport: httpx.AsyncBaseTransport | None = None

    @property
    @abstractmethod
    def base_url(self) -> str: ...

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @property
    @abstractmethod
    def webhook_configured(self) -> bool: ...

    @abstractmethod
    def _client_args(self) -> dict[str, Any]: ...

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self.configured:
            raise NotConfigured(self.name)
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                transport=self.transport,
                timeout=billing_settings.billing_http_timeout_seconds,
                **self._client_args(),
            ) as client:
                response = await client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} could not be reached ({type(exc).__name__})", definite=False) from exc
        if response.status_code >= 400:
            definite = response.status_code < 500 and response.status_code not in (408, 409, 429)
            raise ProviderError(
                f"{self.name} answered {response.status_code}: {self._reason(response)}",
                definite=definite,
                status=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError(f"{self.name} sent an unreadable answer", definite=False) from exc

    @staticmethod
    def _reason(response: httpx.Response) -> str:
        try:
            data = response.json()
            error = data.get("error") or data  # Cashfree does not nest it
            return str(error.get("description") or error.get("message") or "no reason given")[:300]
        except (ValueError, AttributeError):
            return "no reason given"

    @abstractmethod
    async def create_plan(self, *, name: str, amount_minor: int, currency: str, interval: str) -> str: ...

    @abstractmethod
    async def create_checkout(
        self,
        *,
        plan_ref: str,
        plan_name: str,
        quantity: int,
        interval: str,
        reference: str,
        email: str,
        customer_name: str,
        phone: str | None = None,
    ) -> CheckoutResult: ...

    @abstractmethod
    async def abandon_checkout(self, *, subscription_id: str | None, session_id: str | None) -> None:
        """Make an unpaid checkout unusable. Raises ProviderError when it cannot."""

    @abstractmethod
    async def verify_checkout(
        self,
        *,
        subscription_id: str | None,
        session_id: str | None,
        reference: str,
        proof: Mapping[str, str | None],
    ) -> tuple[str, list[ProviderPayment]]:
        """Check the browser's proof of payment. Returns the subscription id and the payments behind it."""

    @abstractmethod
    async def fetch_subscription(self, subscription_id: str) -> ProviderSubscription: ...

    @abstractmethod
    async def fetch_invoice_payment(self, invoice_id: str) -> ProviderPayment | None: ...

    @abstractmethod
    async def cancel(self, subscription_id: str, *, at_period_end: bool) -> None: ...

    @abstractmethod
    async def change(
        self, subscription_id: str, *, plan_ref: str, quantity: int, immediately: bool, reference: str
    ) -> str | None:
        """Move to another price. Immediate changes are prorated and charged by the provider now; others are
        billed from the next period. Returns a page where the customer must finish paying, if there is one."""

    @abstractmethod
    async def cancel_change(self, subscription_id: str, *, plan_ref: str, quantity: int) -> None:
        """Drop a change that is not in force yet and stay on `plan_ref`."""

    @abstractmethod
    async def start_card_update(self, subscription_id: str, *, reference: str) -> dict[str, Any]:
        """What the browser needs to open the provider's own card page. Card data never reaches us."""

    @abstractmethod
    async def finish_card_update(self, subscription_id: str, *, reference: str, session_id: str | None) -> None: ...

    @abstractmethod
    async def refund(self, refund_ref: str, *, amount_minor: int, reference: str) -> ProviderRefund: ...

    @abstractmethod
    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent:
        """Verify the signature, then translate the event. Raises SignatureError."""
