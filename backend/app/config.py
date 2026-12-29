import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = Path(os.environ.get("ENV_FILE", str(ROOT_DIR / ".env")))
load_dotenv(ENV_PATH)


class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    debug: bool = os.getenv("DEBUG", "False").lower() in ("true", "1", "t")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT") or "8765")

    database_url: str = os.getenv("DATABASE_URL", "")
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "")
    jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES") or "720")

    admin_invite_code: str = os.getenv("ADMIN_INVITE_CODE", "")
    github_token: str = os.getenv("GITHUB_TOKEN", "")
    ai_api_base_url: str = os.getenv("AI_API_BASE_URL", "https://api.openai.com/v1")
    ai_api_key: str = os.getenv("AI_API_KEY", "")
    ai_model: str = os.getenv("AI_MODEL", "gpt-4o-mini")
    auto_min_pass_rate: float = float(os.getenv("AUTO_MIN_PASS_RATE") or "85")


settings = Settings()

if not settings.database_url:
    raise RuntimeError("DATABASE_URL must be set in .env or the environment")
if not settings.jwt_secret_key:
    raise RuntimeError("JWT_SECRET_KEY must be set in .env or the environment")