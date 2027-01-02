"""Environment-based configuration. The process refuses to start when it is invalid."""

from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import (
    EmailStr,
    Field,
    HttpUrl,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    UrlConstraints,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

AsyncPostgresDsn = Annotated[
    PostgresDsn, UrlConstraints(allowed_schemes=["postgresql+asyncpg"], host_required=True)
]


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    environment: Environment
    app_name: str = "App"

    database_url: AsyncPostgresDsn
    database_pool_size: int = Field(default=10, ge=1)
    database_max_overflow: int = Field(default=10, ge=0)

    valkey_url: RedisDsn

    # The address people use in their browser. Email links point to it, and only requests from it
    # may change data.
    web_base_url: HttpUrl

    email_from: EmailStr
    smtp_host: str
    smtp_port: int = 587
    smtp_security: Literal["none", "starttls", "tls"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None

    # Any S3-compatible storage. The public address is the one that browsers use, for when it is
    # not the same as from here.
    s3_endpoint_url: HttpUrl
    s3_public_url: HttpUrl | None = None
    s3_region: str = "us-east-1"
    s3_bucket: str
    s3_access_key_id: str
    s3_secret_access_key: SecretStr
    max_upload_bytes: int = Field(default=5 * 1024**3, ge=1)

    rate_limits_enabled: bool = True
    # Refuse passwords known from data breaches (Pwned Passwords). On when deployed, if not set.
    check_leaked_passwords: bool | None = None

    # Errors go to GlitchTip or Sentry when set. RELEASE is the image's commit, set at build time.
    sentry_dsn: SecretStr | None = None
    release: str | None = None

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    @model_validator(mode="after")
    def _require_security_when_deployed(self) -> Self:
        if self.environment in (Environment.STAGING, Environment.PRODUCTION):
            if self.web_base_url.scheme != "https":
                raise ValueError("web_base_url must use https")
            if (self.s3_public_url or self.s3_endpoint_url).scheme != "https":
                raise ValueError("the address of the storage for browsers must use https")
            if self.smtp_security == "none":
                raise ValueError("smtp_security must not be none")
            if not self.rate_limits_enabled:
                raise ValueError("rate_limits_enabled must be true")
        return self

    @property
    def checks_leaked_passwords(self) -> bool:
        if self.check_leaked_passwords is not None:
            return self.check_leaked_passwords
        return self.environment in (Environment.STAGING, Environment.PRODUCTION)

    @property
    def web_origin(self) -> str:
        return str(self.web_base_url).rstrip("/")

    @property
    def secure_cookies(self) -> bool:
        return self.web_base_url.scheme == "https"

    @property
    def expose_api_docs(self) -> bool:
        return self.environment is not Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()
