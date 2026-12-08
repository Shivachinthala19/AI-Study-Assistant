from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    AI_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    SECRET_KEY: str = "study-doctor-dev-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'study_doctor.db').as_posix()}"
    CHROMA_PERSIST_DIR: str = str(BACKEND_DIR / "chroma_db")
    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")

    FRONTEND_ORIGIN: str = "http://localhost:5173"

    @property
    def effective_ai_mode(self) -> str:
        provider = (self.AI_PROVIDER or "").strip().lower()
        if provider == "gemini" and self.GEMINI_API_KEY.strip():
            return "gemini"
        if provider == "openai" and self.OPENAI_API_KEY.strip():
            return "openai"
        if self.GEMINI_API_KEY.strip():
            return "gemini"
        if self.OPENAI_API_KEY.strip():
            return "openai"
        return "demo"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.CHROMA_PERSIST_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    return settings
