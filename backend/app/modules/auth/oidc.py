"""Sign-in with Google and, where configured, with Claude (OpenID Connect, code flow with PKCE).

"Sign in with Claude" is a beta service that only tells us who someone is. It gives no access to
that person's Claude subscription: every AI request uses the platform's own API key.
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError, NotConfigured
from app.models import User
from app.modules.auth import service
from app.security import audit, decrypt, encrypt

FLOW_COOKIE = "nx_oauth"
FLOW_SECONDS = 600


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    authorize_url: str
    token_url: str
    jwks_url: str
    issuers: tuple[str, ...]
    algorithms: tuple[str, ...]
    sub_field: str

    @property
    def client_id(self) -> str:
        return getattr(settings, f"{self.name}_client_id")

    @property
    def client_secret(self) -> str:
        return getattr(settings, f"{self.name}_client_secret")

    @property
    def redirect_uri(self) -> str:
        return (getattr(settings, f"{self.name}_redirect_uri")
                or f"{settings.api_url.rstrip('/')}{settings.api_prefix}/auth/{self.name}/callback")


PROVIDERS = {
    "google": Provider(
        "google", "Google sign-in", "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token", "https://www.googleapis.com/oauth2/v3/certs",
        ("https://accounts.google.com", "accounts.google.com"), ("RS256",), "google_sub"),
    "claude": Provider(
        "claude", "Sign in with Claude", "https://auth.claude.com/oauth/authorize",
        "https://auth.claude.com/v1/oauth/token", "https://identity.anthropic.com/users/jwks.json",
        ("https://identity.anthropic.com/users",), ("ES256", "RS256"), "claude_sub"),
}
_keys: dict[str, tuple[float, jwt.PyJWKSet]] = {}


def provider(name: str) -> Provider:
    p = PROVIDERS[name]
    if not (p.client_id and p.client_secret):
        raise NotConfigured(p.label)
    return p


def failed(reason: str = "sign_in_failed") -> AppError:
    return AppError(400, reason, "Sign-in did not finish. Please try again.")


def start(p: Provider) -> tuple[str, str]:
    """The provider's page to open, and the encrypted cookie that ties the answer to this browser."""
    flow = {"p": p.name, "state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24),
            "verifier": secrets.token_urlsafe(48), "exp": int(time.time()) + FLOW_SECONDS}
    digest = hashlib.sha256(flow["verifier"].encode()).digest()
    query = {"client_id": p.client_id, "redirect_uri": p.redirect_uri, "response_type": "code",
             "scope": "openid email profile", "state": flow["state"], "nonce": flow["nonce"],
             "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
             "code_challenge_method": "S256"}
    return f"{p.authorize_url}?{urlencode(query)}", encrypt(json.dumps(flow))


async def _signing_key(http: httpx.AsyncClient, p: Provider, kid: str | None):
    cached = _keys.get(p.name)
    for fresh in (False, True):
        if fresh or cached is None or cached[0] < time.time():
            answer = await http.get(p.jwks_url)
            answer.raise_for_status()
            cached = _keys[p.name] = (time.time() + 3600, jwt.PyJWKSet.from_dict(answer.json()))
        for key in cached[1].keys:
            if key.key_id == kid:
                return key
    raise failed()


async def claims_for(p: Provider, cookie: str | None, state: str, code: str) -> dict:
    """Check the answer against the browser's cookie, swap the code and verify the ID token."""
    try:
        flow = json.loads(decrypt(cookie or ""))
    except Exception as exc:
        raise failed() from exc
    if flow["p"] != p.name or flow["exp"] < time.time() or not secrets.compare_digest(
            flow["state"].encode(), state.encode()):
        raise failed()
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            answer = await http.post(p.token_url, data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": p.redirect_uri,
                "client_id": p.client_id, "client_secret": p.client_secret,
                "code_verifier": flow["verifier"]})
            answer.raise_for_status()
            token = answer.json()["id_token"]
            key = await _signing_key(http, p, jwt.get_unverified_header(token).get("kid"))
        claims = jwt.decode(token, key.key, algorithms=list(p.algorithms), audience=p.client_id, leeway=30,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as exc:
        raise failed() from exc
    if claims["iss"] not in p.issuers or not secrets.compare_digest(
            str(claims.get("nonce", "")).encode(), flow["nonce"].encode()):
        raise failed()
    return claims


async def account_for(session: AsyncSession, p: Provider, claims: dict) -> User:
    """Find or create the account. An email address links accounts only when the provider verified it."""
    column = getattr(User, p.sub_field)
    address = str(claims.get("email") or "").lower()
    verified = claims.get("email_verified") is True and bool(address)
    user = await session.scalar(select(User).where(column == claims["sub"]))
    if user is None:
        if not verified:
            raise failed("email_not_verified")
        user = await session.scalar(select(User).where(User.email == address).with_for_update())
        if user is None:
            user = User(email=address, name=str(claims.get("name") or address.split("@")[0])[:200],
                        email_verified=True)
            session.add(user)
            await session.flush()
            await audit(session, user.id, "account.registered", user.id, {"provider": p.name})
        elif not user.email_verified:
            # Someone may have registered this address without owning it: drop what they set.
            user.password_hash, user.email_verified = None, True
            user.mfa_enabled, user.mfa_secret_enc = False, None
            await service.close_sessions(session, user.id)
        setattr(user, p.sub_field, claims["sub"])
        await audit(session, user.id, "account.linked", user.id, {"provider": p.name})
    if not user.is_active:
        raise failed("account_suspended")
    return user
