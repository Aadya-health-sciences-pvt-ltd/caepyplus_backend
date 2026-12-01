"""Application Configuration Module.

Implements 12-factor app configuration using pydantic-settings.
All configuration is loaded from environment variables with sensible defaults.

Environment file loading priority:
1. If APP_ENV is set, loads .env.{APP_ENV} (e.g., .env.dev, .env.prod)
2. Falls back to .env if specific file doesn't exist
3. Environment variables always override file values
"""
import json
import os
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _get_env_file() -> str | tuple[str, ...]:
    """
    Determine which .env file(s) to load based on APP_ENV.
    
    Priority (later files override earlier):
    1. .env (base defaults)
    2. .env.{APP_ENV} (environment-specific overrides)
    
    Returns:
        Tuple of env file paths to load (in order of priority)
    """
    # Get APP_ENV from environment (not from file yet)
    app_env = os.getenv("APP_ENV", "").lower()

    # Map environment values to file suffixes
    env_to_file = {
        "dev": "dev",
        "development": "dev",
        "prod": "prod",
        "production": "prod",
        "staging": "staging",
        "test": "test",
    }

    file_suffix = env_to_file.get(app_env, app_env)

    # Build list of env files (order: base first, then specific - later overrides earlier)
    env_files: list[str] = []

    # Base .env first (lowest priority)
    if Path(".env").exists():
        env_files.append(".env")

    # Environment-specific file second (overrides base)
    if file_suffix:
        env_specific = f".env.{file_suffix}"
        if Path(env_specific).exists():
            env_files.append(env_specific)

    # Return tuple for pydantic-settings
    if env_files:
        return tuple(env_files)
    return ".env"  # Default even if doesn't exist


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    Follows the 12-factor app methodology for configuration management.
    All settings can be overridden via environment variables.
    
    Environment file loading:
    - Set APP_ENV=dev to load .env.dev
    - Set APP_ENV=prod to load .env.prod
    - Falls back to .env if specific file doesn't exist
    """

    model_config = SettingsConfigDict(
        env_file=_get_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ========================================
    # Application Settings
    # ========================================
    APP_NAME: str = Field(
        default="doctor-onboarding-service",
        description="Application name used in logging and metrics"
    )
    APP_VERSION: str = Field(
        default="2.0.0",
        description="Semantic version of the application"
    )
    APP_ENV: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Deployment environment"
    )
    DEBUG: bool = Field(
        default=False,
        description="Enable debug mode (never enable in production)"
    )

    # ========================================
    # Server Configuration
    # ========================================
    HOST: str = Field(default="0.0.0.0", description="Server host")
    PORT: int = Field(default=8000, ge=1, le=65535, description="Server port")
    WORKERS: int = Field(default=1, ge=1, description="Number of worker processes")
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Logging level"
    )
    ROOT_PATH: str = Field(
        default="", 
        description="Base path for the application router, e.g. /api"
    )

    # ========================================
    # Database Configuration (PostgreSQL)
    # ========================================

    DATABASE_URL: str = Field(
        default="",
        description="PostgreSQL database connection URL (SQLAlchemy asyncpg format). Required in production."
    )

    DATABASE_POOL_SIZE: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Database connection pool size"
    )
    DATABASE_MAX_OVERFLOW: int = Field(
        default=10,
        ge=0,
        description="Max overflow connections beyond pool size"
    )
    DATABASE_POOL_TIMEOUT: int = Field(
        default=30,
        ge=1,
        description="Timeout for getting connection from pool (seconds)"
    )
    DATABASE_ECHO: bool = Field(
        default=False,
        description="Echo SQL statements to logs"
    )

    # ========================================
    # Google Gemini AI Configuration
    # ========================================

    GOOGLE_API_KEY: str = Field(
        default="",
        description="Google AI Studio API key for Gemini"
    )

    # ========================================
    # Google Cloud / Vertex AI Configuration
    # ========================================
    GOOGLE_CLOUD_PROJECT: str = Field(
        default="",
        description="Google Cloud project ID for Vertex AI (e.g. linqmd-470410)"
    )
    GOOGLE_CLOUD_LOCATION: str = Field(
        default="us-central1",
        description="Google Cloud region for Vertex AI Live API"
    )
    GCP_SERVICE_ACCOUNT_JSON: str = Field(
        default="",
        description=(
            "Inline service account JSON for Vertex AI "
            "(e.g. from AWS Secrets Manager on ECS)"
        ),
    )

    GEMINI_MODEL: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model to use for AI operations"
    )
    GEMINI_RESUME_MODEL: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model for resume/CV extraction (generateContent / vision)",
    )
    GEMINI_RESUME_MAX_TOKENS: int = Field(
        default=8192,
        ge=256,
        description="Max output tokens for resume/CV extraction (JSON can be large)",
    )
    GEMINI_MAX_RETRIES: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Maximum retry attempts for Gemini API calls"
    )
    GEMINI_RETRY_DELAY: float = Field(
        default=1.0,
        ge=0.1,
        description="Initial delay between retries (seconds)"
    )
    GEMINI_TIMEOUT: int = Field(
        default=60,
        ge=5,
        description="Timeout for Gemini API requests (seconds)"
    )
    GEMINI_TEMPERATURE: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="Temperature for AI generation (lower = more deterministic)"
    )
    GEMINI_MAX_TOKENS: int = Field(
        default=4096,
        ge=100,
        description="Maximum tokens in AI response"
    )

    # ========================================
    # Security Configuration
    # ========================================
    SECRET_KEY: str = Field(
        default="change-me-in-production-use-strong-random-key",
        min_length=32,
        description="Secret key for JWT signing"
    )
    ALGORITHM: str = Field(
        default="HS256",
        description="JWT signing algorithm"
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=120,
        ge=1,
        description="JWT access token expiration time (minutes)"
    )

    # LinQ360: Practice Hub workspace JWT secret (AUTH_JWT_SECRET).
    WORKSPACE_JWT_SECRET: str | None = Field(
        default=None,
        description="LinQ360 workspace identity/select HS256 secret",
    )

    # LinQ360: in-app clear of workspace_doctor_dashboard only.
    LINQ360_DASHBOARD_CLEAR_ENABLED: bool = Field(
        default=False,
        description="LinQ360: enable in-app workspace dashboard clear",
    )
    LINQ360_DASHBOARD_CLEAR_AT: str = Field(
        default="00:00",
        description="LinQ360: clear time HH:MM",
    )
    LINQ360_DASHBOARD_CLEAR_TZ: str = Field(
        default="Asia/Kolkata",
        description="LinQ360: clear timezone",
    )
    LINQ360_WEBHOOK_KEY: str = Field(
        default="",
        description=(
            "LinQ360: shared secret for Nest dashboard webhooks "
            "(header X-Linq360-Webhook-Key); empty skips key check"
        ),
    )

    # OIDC (linqmd_workspace_backend_code's Authorization Server), additive
    # alongside the legacy SECRET_KEY/HS256 scheme above. OIDC_ENABLED false/
    # unset: _decode_jwt is unchanged, legacy HS256 only. true: also accepts
    # RS256 tokens from OIDC_ISSUER, scoped to OIDC_AUDIENCE. Resource-server
    # verification only - this does not change caepy's own doctor login flow.
    OIDC_ENABLED: bool = Field(
        default=False,
        description="Accept RS256 OIDC tokens alongside the legacy HS256 scheme"
    )
    OIDC_ISSUER: str | None = Field(
        default=None,
        description="linqmd_workspace_backend_code OIDC issuer URL (from env only)"
    )
    OIDC_AUDIENCE: str | None = Field(
        default=None,
        description="This service's OIDC resource identifier / aud (from env only)"
    )

    # Outbound (client_credentials) side of the same OIDC issuer - used by
    # OidcHttpClient to mint tokens for calling other resource servers
    # (e.g. communication). No-op when either is unset.
    OIDC_CLIENT_ID: str | None = Field(
        default=None,
        description="This service's OIDC client_id for client_credentials"
    )
    OIDC_CLIENT_SECRET: str | None = Field(
        default=None,
        description="This service's OIDC client_secret for client_credentials"
    )

    # ========================================
    # CORS Configuration
    # ========================================
    CORS_ORIGINS: str = Field(
        default="http://localhost:3000",
        description=(
            "Comma-separated list of allowed CORS origins. "
            "Set to explicit origins (e.g. https://app.linqmd.com) in production — "
            "browsers reject credentials when the server echoes the wildcard '*'."
        ),
    )
    CORS_ALLOW_CREDENTIALS: bool = Field(
        default=False,
        description=(
            "Allow credentials (cookies, Authorization header) in CORS requests. "
            "Must be False when CORS_ORIGINS='*' (browsers block wildcard + credentials). "
            "Set to True only when CORS_ORIGINS lists explicit origins."
        ),
    )
    CORS_ALLOW_METHODS: str = Field(
        default="GET,POST,PUT,DELETE,OPTIONS,PATCH",
        description="Comma-separated list of allowed HTTP methods"
    )
    CORS_ALLOW_HEADERS: str = Field(
        default="*",
        description="Comma-separated list of allowed headers"
    )

    # ========================================
    # File Upload Settings
    # ========================================
    MAX_FILE_SIZE_MB: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum upload file size in MB"
    )
    ALLOWED_EXTENSIONS: str = Field(
        default="pdf,png,jpg,jpeg,doc,docx",
        description="Comma-separated list of allowed file extensions"
    )

    # ========================================
    # Rate Limiting
    # ========================================
    RATE_LIMIT_REQUESTS: int = Field(
        default=100,
        ge=1,
        description="Maximum requests per window"
    )
    RATE_LIMIT_WINDOW_SECONDS: int = Field(
        default=60,
        ge=1,
        description="Rate limit window in seconds"
    )


    # ========================================
    # Blob Storage Configuration
    # ========================================
    STORAGE_BACKEND: Literal["local", "s3"] = Field(
        default="local",
        description="Storage backend to use: 'local' for filesystem, 's3' for AWS S3"
    )

    # Local Storage Settings
    BLOB_STORAGE_PATH: str = Field(
        default="./blob_storage",
        description="Local filesystem path for blob storage"
    )
    BLOB_BASE_URL: str = Field(
        default="/api/v1/blobs",
        description="Base URL for serving blobs (local storage)"
    )

    # AWS S3 Settings
    AWS_ACCESS_KEY_ID: str = Field(
        default="",
        description="AWS access key ID for S3"
    )
    AWS_SECRET_ACCESS_KEY: str = Field(
        default="",
        description="AWS secret access key for S3"
    )
    AWS_REGION: str = Field(
        default="us-east-1",
        description=(
            "AWS region for S3 client and SigV4 presigned URLs; must match the bucket region or GET returns 403. "
            "ECS injects AWS_S3_REGION from Secrets Manager — we accept it as an alias so it is not ignored."
        ),
        validation_alias=AliasChoices("AWS_REGION", "AWS_S3_REGION"),
    )
    AWS_S3_BUCKET: str = Field(
        default="",
        description="S3 bucket name for blob storage"
    )
    AWS_S3_PREFIX: str = Field(
        default="doctors",
        description="Prefix for S3 object keys (e.g., 'doctors' -> doctors/123/photo.jpg)"
    )
    AWS_S3_USE_SIGNED_URLS: bool = Field(
        default=False,
        description="Use signed URLs for S3 objects (True) or public URLs (False)"
    )
    AWS_S3_SIGNED_URL_EXPIRY: int = Field(
        default=3600,
        ge=60,
        le=604800,
        description="Signed URL expiry time in seconds (default 1 hour)"
    )
    # ========================================
    # Email / SMTP Configuration
    # ========================================
    EMAIL_ENABLED: bool = Field(
        default=False,
        description=(
            "Enable outbound email sending.  Set to True and configure the "
            "SMTP_* variables below to activate email notifications."
        ),
    )
    SMTP_HOST: str = Field(
        default="",
        description="SMTP server hostname (e.g. smtp.gmail.com, smtp.sendgrid.net)",
    )
    SMTP_PORT: int = Field(
        default=587,
        ge=1,
        le=65535,
        description="SMTP server port (587 = STARTTLS, 465 = SSL/TLS, 25 = plain)",
    )
    SMTP_USERNAME: str = Field(
        default="",
        description="SMTP authentication username",
    )
    SMTP_PASSWORD: str = Field(
        default="",
        description="SMTP authentication password / API key",
    )
    SMTP_USE_TLS: bool = Field(
        default=True,
        description="Use STARTTLS upgrade on the SMTP connection (port 587)",
    )
    SMTP_USE_SSL: bool = Field(
        default=False,
        description="Use implicit SSL from connection open (port 465). Mutually exclusive with SMTP_USE_TLS.",
    )
    EMAIL_FROM_ADDRESS: str = Field(
        default="",
        description="From address for all outbound emails (e.g. noreply@linqmd.com)",
    )
    EMAIL_FROM_NAME: str = Field(
        default="LinQMD Platform",
        description="Display name in the From header of outbound emails",
    )
    EMAIL_TEMPLATES_PATH: str = Field(
        default="config/email_templates.yaml",
        description="Path to the YAML file containing email subject/body templates",
    )
    EMAIL_TIMEOUT_SECONDS: int = Field(
        default=10,
        ge=1,
        le=60,
        description="Timeout for SMTP connection and send operations (seconds)",
    )

    # ========================================
    # LinQMD Integration Configuration
    # ========================================
    LINQMD_API_TIMEOUT: int = Field(
        default=30,
        ge=5,
        description="Timeout for LinQMD API requests (seconds)"
    )
    LINQMD_PRACTICE_HUB_API_URL: str = Field(
        default="",
        description=(
            "LinQMD Practice Hub API base URL (e.g. https://dev.linqmd.com). "
            "Endpoint paths are appended in code or via LINQMD_PRACTICE_HUB_USER_CREATE_PATH."
        ),
    )
    LINQMD_PRACTICE_HUB_USER_CREATE_PATH: str = Field(
        default="/api/user/create",
        description="Path for LinQMD user creation, appended to LINQMD_PRACTICE_HUB_API_URL",
    )
    LINQMD_PRACTICE_HUB_USER_UPDATE_PATH: str = Field(
        default="/api/user/update/{linqmd_user_id}",
        description=(
            "Path for LinQMD user profile update; {linqmd_user_id} is replaced with "
            "doctor_linqmd_credentials.linqmd_user_id"
        ),
    )
    LINQMD_PRACTICE_HUB_LOGIN_PATH: str = Field(
        default="/api/caepy/auth/login",
        description="Path for Practice Hub Caepy login, appended to LINQMD_PRACTICE_HUB_API_URL",
    )
    LINQMD_PRACTICE_HUB_BLOGS_PATH: str = Field(
        default="/api/caepy/blogs",
        description="Path for Practice Hub blog publish, appended to LINQMD_PRACTICE_HUB_API_URL",
    )
    LINQMD_PRACTICE_HUB_AUTH_TOKEN: str = Field(
        default="",
        description="Basic Authentication token for LinQMD Practice Hub API"
    )
    LINQMD_PRACTICE_HUB_COOKIE: str = Field(
        default="",
        description="Pre-authenticated cookie for LinQMD Practice Hub API if necessary"
    )
    AI_SUGGESTIONS_OPEN_DOMAINS: str = Field(
        default="[]",
        description=(
            "Trusted origins for LinQ360 dashboard webhook domain auth bypass "
            '(JSON array or comma-separated), e.g. '
            '["https://dev1.linqmd.com","https://app.linqmd.com"]'
        ),
    )
    DEBOUNCE_WINDOW_MS: int = Field(
        default=2000,
        ge=0,
        description=(
            "In-memory dashboard webhook debounce window in milliseconds "
            "(group key: ws_user_id + workspace_id). Redis optional later."
        ),
    )

    # ========================================
    # SMS/OTP Configuration (onlysms.co.in)
    # ========================================

    SMS_API_BASE_URL: str = Field(
        default="https://onlysms.co.in/api/otp.aspx",
        description="SMS API base URL"
    )
    SMS_USER_ID: str = Field(
        default="",
        description="SMS API user ID (required for SMS functionality)"
    )
    SMS_USER_PASS: str = Field(
        default="",
        description="SMS API user password (required for SMS functionality)"
    )
    SMS_GSM_ID: str = Field(
        default="linQMD",
        description="SMS sender ID (GSM ID)"
    )
    SMS_PE_ID: str = Field(
        default="1701171921100574462",
        description="SMS Principal Entity ID (DLT registered)"
    )
    SMS_TEMPLATE_ID: str = Field(
        default="1707172361651556820",
        description="SMS Template ID (DLT registered)"
    )

    SMS_OTP_MESSAGE_TEMPLATE: str = Field(
        default=(
            "Hi! OTP for booking an appointment with LinQMD is: {otp}. "
            "Please do not share it with anyone. linQMD."
        ),
        description=(
            "SMS OTP message template. Must match DLT registered template "
            "exactly. Use {otp} as placeholder for the OTP value."
        ),
    )

    LINQMD_COMMUNICATION_SERVICE_URL: str = Field(
        default="https://communication-service-61gl.onrender.com/communication",
        description="URL for the external communication service for WhatsApp delivery"
    )

    # OTP Settings
    OTP_LENGTH: int = Field(
        default=6,
        ge=4,
        le=8,
        description="Length of generated OTP"
    )
    OTP_EXPIRY_SECONDS: int = Field(
        default=300,
        ge=60,
        le=600,
        description="OTP validity period in seconds (default 5 minutes)"
    )
    OTP_MAX_ATTEMPTS: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Maximum OTP verification attempts before expiry"
    )

    # -----------------------------------------------------------------------
    # Development / Testing Bypass
    # -----------------------------------------------------------------------
    SKIP_VERIFY: bool = Field(
        default=False,
        description=(
            "When True, bypasses real SMS sending (OTP request always succeeds) "
            "and accepts any OTP value during verification. "
            "MUST be False (or absent) in production."
        ),
    )
    BULK_VERIFY: bool = Field(
        default=False,
        description=(
            "When True, bulk CSV confirm (phase 2) auto-verifies each persisted row "
            "and attempts LinQMD profile creation using the CSV theme column. "
            "Does not change verify/submit API behavior."
        ),
    )


    # ========================================
    # Redis Configuration (for OTP storage)
    # ========================================
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL (format: redis://[:password@]host:port/db)"
    )
    REDIS_OTP_PREFIX: str = Field(
        default="otp:",
        description="Key prefix for OTP storage in Redis"
    )
    REDIS_ENABLED: bool = Field(
        default=True,
        description="Enable Redis for OTP storage (fallback to in-memory if False or unavailable)"
    )


    # Computed Properties
    # ========================================
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS origins from comma-separated string."""
        if self.CORS_ORIGINS == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def cors_methods_list(self) -> list[str]:
        """Parse CORS methods from comma-separated string."""
        return [method.strip() for method in self.CORS_ALLOW_METHODS.split(",")]

    @property
    def allowed_extensions_list(self) -> list[str]:
        """Parse allowed file extensions from comma-separated string."""
        return [ext.strip().lower() for ext in self.ALLOWED_EXTENSIONS.split(",")]

    @property
    def max_file_size_bytes(self) -> int:
        """Convert MB to bytes."""
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.APP_ENV == "development"

    def linqmd_practice_hub_url(self, path: str) -> str:
        """Join Practice Hub base URL with an API path (e.g. /api/user/create)."""
        base = (self.LINQMD_PRACTICE_HUB_API_URL or "").rstrip("/")
        if not base:
            return path if path.startswith("/") else f"/{path}"
        normalized = path if path.startswith("/") else f"/{path}"
        return f"{base}{normalized}"

    @property
    def linqmd_user_create_url(self) -> str:
        """Full URL for LinQMD user creation POST."""
        return self.linqmd_practice_hub_url(self.LINQMD_PRACTICE_HUB_USER_CREATE_PATH)

    def linqmd_user_update_url(self, linqmd_user_id: str) -> str:
        """Full URL for LinQMD user profile update POST."""
        path = self.LINQMD_PRACTICE_HUB_USER_UPDATE_PATH.format(
            linqmd_user_id=linqmd_user_id
        )
        return self.linqmd_practice_hub_url(path)

    @property
    def linqmd_login_url(self) -> str:
        """Full URL for Practice Hub Caepy login POST."""
        return self.linqmd_practice_hub_url(self.LINQMD_PRACTICE_HUB_LOGIN_PATH)

    @property
    def linqmd_blogs_url(self) -> str:
        """Full URL for Practice Hub blog publish POST."""
        return self.linqmd_practice_hub_url(self.LINQMD_PRACTICE_HUB_BLOGS_PATH)

    @property
    def env_file_loaded(self) -> str:
        """Return which env file(s) were loaded."""
        env_file = _get_env_file()
        if isinstance(env_file, tuple):
            return ", ".join(env_file)
        return env_file


    # ========================================
    # Validators
    # ========================================
    @field_validator("GOOGLE_API_KEY")
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        """Warn if API key is not set."""
        if not v:
            warnings.warn(
                "GOOGLE_API_KEY is not set. AI features will not work.",
                UserWarning,
                stacklevel=2,
            )
        return v

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Require DATABASE_URL; warn (not silently substitute) when absent in dev."""
        if not v:
            warnings.warn(
                "DATABASE_URL is not set. The application will fail on first DB access.",
                UserWarning,
                stacklevel=2,
            )
        return v

    @field_validator("LINQMD_PRACTICE_HUB_API_URL")
    @classmethod
    def normalize_linqmd_practice_hub_base_url(cls, v: str) -> str:
        """Accept base URL only; strip legacy full endpoint URLs if present."""
        if not v:
            return v
        normalized = v.rstrip("/")
        legacy_suffix = "/api/user/create"
        if normalized.endswith(legacy_suffix):
            return normalized[: -len(legacy_suffix)]
        return normalized

    _GCP_SA_REQUIRED_KEYS = frozenset(
        {"type", "project_id", "private_key", "client_email"}
    )

    def parsed_gcp_service_account(self) -> dict[str, Any] | None:
        """Parse inline service account JSON from GCP_SERVICE_ACCOUNT_JSON."""
        raw = (self.GCP_SERVICE_ACCOUNT_JSON or "").strip()
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        if not self._GCP_SA_REQUIRED_KEYS.issubset(data.keys()):
            return None
        if not all(isinstance(data[k], str) and data[k].strip() for k in self._GCP_SA_REQUIRED_KEYS):
            return None
        return data

    def gcp_service_account_project_id(self) -> str | None:
        """Project id from inline service account JSON, if configured."""
        data = self.parsed_gcp_service_account()
        if not data:
            return None
        project_id = str(data.get("project_id", "")).strip()
        return project_id or None

    def has_vertex_credentials(self) -> bool:
        """True when Vertex can authenticate via GCP_SERVICE_ACCOUNT_JSON."""
        return self.parsed_gcp_service_account() is not None

    def resolved_vertex_project(self) -> str:
        """GCP project for Vertex API calls."""
        return (
            (self.GOOGLE_CLOUD_PROJECT or "").strip()
            or self.gcp_service_account_project_id()
            or ""
        )

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        """Validate settings for production environment."""
        # CORS contract: wildcard origins are incompatible with allow_credentials=True.
        # Browsers (per the Fetch spec) reject such responses with a CORS error.
        if self.CORS_ORIGINS.strip() == "*" and self.CORS_ALLOW_CREDENTIALS:
            raise ValueError(
                "CORS_ALLOW_CREDENTIALS cannot be True when CORS_ORIGINS is '*'. "
                "Set CORS_ORIGINS to an explicit comma-separated list of origins."
            )

        if self.is_production:
            if self.DEBUG:
                raise ValueError("DEBUG must be False in production")
            if "change-me" in self.SECRET_KEY.lower():
                raise ValueError("SECRET_KEY must be changed in production")
            if not self.GOOGLE_API_KEY:
                warnings.warn(
                    "GOOGLE_API_KEY is not set in production; Gemini/AI features are disabled.",
                    UserWarning,
                    stacklevel=2,
                )
            if not self.DATABASE_URL:
                raise ValueError("DATABASE_URL must be set in production")
            if "localhost" in self.DATABASE_URL or "127.0.0.1" in self.DATABASE_URL:
                raise ValueError("DATABASE_URL must not point to localhost in production")
            if not self.SMS_USER_ID or not self.SMS_USER_PASS:
                raise ValueError(
                    "SMS_USER_ID and SMS_USER_PASS are required in production "
                    "for OTP functionality"
                )
            if self.OIDC_ENABLED and not self.OIDC_ISSUER:
                raise ValueError("OIDC_ISSUER must be set in production when OIDC_ENABLED is true")
            if not os.environ.get("FIREBASE_PROJECT_ID"):
                warnings.warn(
                    "FIREBASE_PROJECT_ID is not set in production; Google Sign-In will not work.",
                    UserWarning,
                    stacklevel=2,
                )
            if not os.environ.get("FIREBASE_WEB_API_KEY"):
                warnings.warn(
                    "FIREBASE_WEB_API_KEY is not set in production; Google Sign-In will not work.",
                    UserWarning,
                    stacklevel=2,
                )
            if self.SKIP_VERIFY:
                raise ValueError(
                    "SKIP_VERIFY must be False in production. "
                    "This flag is only for development/testing."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance.

    ``lru_cache`` ensures ``Settings()`` is constructed exactly once.
    Prefer ``get_settings()`` over the module-level ``settings`` alias so
    that the construction is deferred until the first call (and can be
    overridden in tests via ``get_settings.cache_clear()``).
    """
    return Settings()
