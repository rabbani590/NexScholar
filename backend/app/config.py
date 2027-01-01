"""Application settings, read from environment variables (or a local .env file)."""

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET = "development-only-secret-change-me-0000000000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- general -----------------------------------------------------------
    app_name: str = "NexScholar"
    environment: str = "development"  # development | test | staging | production
    api_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8000"
    cors_origins: str = ""  # comma separated; frontend_url is always allowed
    secret_key: str = DEV_SECRET
    # Encrypts stored secrets: provider API keys and two-step sign-in. Kept apart from SECRET_KEY so that either
    # can change alone. To replace it, put the old value in MASTER_KEY_PREVIOUS until the secrets are saved again.
    master_key: str = ""
    master_key_previous: str = ""
    log_level: str = "INFO"
    sentry_dsn: str = ""
    engine_path: str = str(REPO_ROOT / "engine")

    # --- stores ------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://nexscholar:nexscholar@localhost:5432/nexscholar"
    db_pool_size: int = 10
    redis_url: str = "redis://localhost:6379/0"

    # --- sessions and accounts ---------------------------------------------
    cookie_secure: bool = True
    cookie_domain: str = ""
    session_days: int = 14
    session_idle_hours: int = 72
    admin_session_hours: int = 12
    verify_token_hours: int = 48
    reset_token_minutes: int = 45
    rate_limit_enabled: bool = True

    # --- Google sign-in ----------------------------------------------------
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""  # default: {api_url}{api_prefix}/auth/google/callback

    # --- Sign in with Claude (beta; identity only, never API billing) ---------
    claude_client_id: str = ""
    claude_client_secret: str = ""
    claude_redirect_uri: str = ""

    # --- email -------------------------------------------------------------
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    email_from: str = ""

    # --- AI ----------------------------------------------------------------
    anthropic_api_key: str = ""
    ai_monthly_budget_usd: float = 30.0

    # --- object storage ----------------------------------------------------
    s3_bucket: str = ""
    s3_region: str = ""
    s3_endpoint_url: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    storage_dir: str = "./storage"  # used only when s3_bucket is empty
    max_upload_mb: int = 50

    # --- payments ----------------------------------------------------------
    cashfree_app_id: str = ""
    cashfree_secret_key: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # --- literature services -----------------------------------------------
    contact_email: str = ""  # sent to Crossref and PubMed only when set
    openalex_api_key: str = ""  # without one OpenAlex allows only a small daily budget
    semantic_scholar_api_key: str = ""
    ncbi_api_key: str = ""
    # Research Alerts. The checks share the daily budget of the OpenAlex key with the literature search.
    alert_max_watches: int = 25  # for each account
    alert_checks_per_hour: int = 10  # for the whole platform; one check needs up to four lookups

    @property
    def is_production(self) -> bool:
        return self.environment in {"production", "staging"}

    @property
    def allowed_origins(self) -> list[str]:
        extra = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return list(dict.fromkeys([self.frontend_url.rstrip("/"), *extra]))

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.email_from)

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def claude_signin_configured(self) -> bool:
        return bool(self.claude_client_id and self.claude_client_secret)

    @model_validator(mode="after")
    def _safe_production(self) -> "Settings":
        if self.is_production:
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be set to a random value of at least 32 characters")
            if len(self.master_key) < 32 or self.master_key == self.secret_key:
                raise ValueError("MASTER_KEY must be set to its own random value of at least 32 characters")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must stay on in production")
        return self

    @model_validator(mode="after")
    def normalize_database_url(self):
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]

        if "?" in url:
            base, query = url.split("?", 1)
            from urllib.parse import parse_qsl, urlencode

            params = [(key, value) for key, value in parse_qsl(query) if key.lower() != "sslmode"]
            sslmode = dict(parse_qsl(query)).get("sslmode")
            if sslmode:
                params.append(("ssl", sslmode))
            query = urlencode(params)
            url = f"{base}?{query}" if query else base

        self.database_url = url
        return self


settings = Settings()
