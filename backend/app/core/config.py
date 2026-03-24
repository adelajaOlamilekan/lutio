import secrets
import warnings
from typing import Annotated, Any, Literal

from pydantic import (
    AnyUrl,
    BeforeValidator,
    EmailStr,
    HttpUrl,
    PostgresDsn,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    TOTP_ENC_KEY: str
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"
    OTP_PEPPER: str
    OTP_LENGTH: int = 6
    OTP_TTL_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5
    BACKUP_CODE_COUNT: int = 10
    INVITE_TOKEN_TTL_DAYS: int = 7


    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] 
        # + [
        #     self.FRONTEND_HOST
        # ]

    PROJECT_NAME: str = "LMS_WINDOWING"
    SENTRY_DSN: HttpUrl | None = None
    FRONTEND_HOST: str
    FRONTEND_RESET_URL: str
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""
    # RABBITMQ_USER: str
    # RABBITMQ_PASSWORD: str
    # RABBITMQ_PORT: str
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY : str
    AWS_REGION: str
    
    # @computed_field
    # @property
    # def RABBITMQ_URL(self)-> str:
    #     return f"amqp://{self.RABBITMQ_USER}:{self.RABBITMQ_PASSWORD}@rabbitmq:{self.RABBITMQ_PORT}/"
    
    # RABBITMQ_QUEUE_CREATE_CHAMBER: str = "create_chamber"
    # CHAMBER_RETRY_QUEUE: str = "create_chamber.retry"
    # CHAMBER_DLQ: str = "create_chamber.dlq"
    # CHAMBER_RETRY_DELAY: int = 60000
    # CHAMBER_UPLOAD_DIR: str

    # TERRAFORM_MODULE_DIR: str
    # AWS_REGION: str
    # DEFAULT_INSTANCE_TYPE: str
    # DEFAULT_SUBNET_ID: str
    # DEFAULT_SG_IDS: str

    # TFSTATE_BUCKET: str
    # TFSTATE_REGION: str
    # TFLOCK_TABLE: str
    ASSETS_BUCKET: str
    BUCKET_URL_TTL: int
    
    SOKETI_APP_ID: str 
    SOKETI_APP_KEY: str
    SOKETI_APP_SECRET: str
    SOKETI_HOST: str 
    SOKETI_PORT: int
    SOKETI_SCHEME: str
    SOKETI_USE_SSL: bool = True
    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None
    REDIS_HOST: str | None = None
    REDIS_PORT: str | None = None


    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore
