"""App settings, read from environment variables (.env file)."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")  or f"sqlite:///{BASE_DIR / 'printflow.db'}"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-only-change-me")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    # "auto" = AI mode when a key exists, else demo. "demo" forces demo mode.
    AI_MODE: str = os.getenv("AI_MODE", "auto").lower()
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "15"))
    CORS_ORIGINS: list[str] = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    TOKEN_HOURS: int = int(os.getenv("TOKEN_HOURS", "12"))
    # Public address of the website. QR codes point here, so set it to your real domain before printing QR codes.
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:5173").rstrip("/")

    @property
    def ai_enabled(self) -> bool:
        return self.AI_MODE != "demo" and bool(self.GEMINI_API_KEY)


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
