"""Application settings. Everything secret comes from environment variables / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    app_env: str = "development"  # development | test | production
    demo_mode: bool = True  # enables synthetic data tools and the simulated clock

    database_url: str
    secret_key: str
    data_encryption_key: str  # Fernet key(s), comma separated; first one encrypts

    access_token_minutes: int = 60
    worker_token_minutes: int = 30
    cookie_secure: bool = False  # set true behind HTTPS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    storage_dir: Path = BACKEND_DIR / "storage"
    max_upload_mb: int = 10

    llm_provider: str = "mock"  # mock | anthropic | openai_compatible
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    ocr_provider: str = "auto"  # auto | off (off = a person reads every paper)
    stt_provider: str = "auto"  # auto | off (auto = use the local speech model if it has been downloaded)
    translate_provider: str = "local"  # local | off
    models_dir: Path = BACKEND_DIR / "models"

    # Demonstration only: the dashboards open without a password, on this computer only.
    open_dashboards: bool = False
    open_dashboards_network: str = "127.0.0.0/8,::1/128"

    # Set only by share_online_windows.bat, for as long as its window is open.
    share_host: str = ""  # the one public address that may also open the demonstration
    files_in_db: bool = False  # Vercel keeps no files of its own, so the encrypted files go into the database there
    voice_in_browser: bool = False  # Vercel only: the speech models do not fit there, so the visitor's browser turns speech into text
    site_dir: Path | None = None  # the finished website, served by this backend itself

    # Protection of the public link.
    behind_proxy: bool = False  # true only on Vercel, which itself writes the visitor's address into a header
    owner_email: str = ""  # the owner's own account is made from these two at the start; they come from KEEP_PRIVATE.json
    owner_password: str = ""

    monitoring_interval_minutes: int = 30  # 0 disables the background monitor

    @field_validator("secret_key")
    @classmethod
    def _strong_secret(cls, v: str) -> str:
        if len(v) < 32 or v.startswith("CHANGE"):
            raise ValueError("SECRET_KEY must be a random value of 32+ characters. Run: python -m app.setup_env")
        return v

    @field_validator("data_encryption_key")
    @classmethod
    def _fernet(cls, v: str) -> str:
        from cryptography.fernet import Fernet

        try:
            for part in v.split(","):
                Fernet(part.strip().encode())
        except Exception as exc:
            raise ValueError("DATA_ENCRYPTION_KEY is not a valid Fernet key. Run: python -m app.setup_env") from exc
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
