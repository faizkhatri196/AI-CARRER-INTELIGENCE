import os
import secrets
from typing import List


def _parse_origins(raw: str) -> List[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


class Settings:
    PROJECT_NAME: str = "AI Career & Recruitment Intelligence"
    VERSION: str = "2.0.0"
    API_PREFIX: str = "/api"

    # Environment
    ENVIRONMENT: str = os.environ.get(
        "ENVIRONMENT",
        "production" if os.environ.get("RENDER", "").lower() == "true" else "development",
    ).lower()
    IS_PRODUCTION: bool = ENVIRONMENT == "production"

    # Security — never hardcode static secrets in source control
    _env_secret: str = os.environ.get("JWT_SECRET_KEY") or os.environ.get("SECRET_KEY") or ""
    if IS_PRODUCTION and len(_env_secret.strip()) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY (or SECRET_KEY) must be set to at least 32 characters in production."
        )
    SECRET_KEY: str = _env_secret.strip() if _env_secret.strip() else secrets.token_urlsafe(32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", 60 * 24))

    # Database — never hardcode database credentials in source control
    MONGO_URI: str = os.environ.get("MONGO_URI", "").strip()
    if IS_PRODUCTION and not MONGO_URI:
        raise RuntimeError("MONGO_URI must be configured in production.")
    DATABASE_NAME: str = os.environ.get("DATABASE_NAME", "ai_career_db")

    # LLM / Groq
    GROQ_API_KEY: str = os.environ.get("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

    # CORS — explicit allowlist only, no wildcard
    _default_origins: List[str] = (
        ["https://ai-carrer-inteligence.vercel.app"]
        if IS_PRODUCTION
        else [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
            "https://ai-carrer-inteligence.vercel.app",
        ]
    )
    _env_origins: List[str] = _parse_origins(os.environ.get("FRONTEND_ALLOWED_ORIGINS", ""))
    CORS_ORIGINS: List[str] = [
        o for o in (_env_origins if _env_origins else _default_origins) if o != "*"
    ]

    # Storage & Batch Limits
    MAX_UPLOAD_SIZE_MB: int = 15
    MAX_BATCH_FILES: int = 250
    CONCURRENT_WORKERS: int = 5

    # Redis & Background Queue (Stage 1)
    REDIS_URL: str = os.environ.get("REDIS_URL", "").strip()

    # Private Object Storage (Stage 1)
    OBJECT_STORAGE_ENDPOINT: str = os.environ.get("OBJECT_STORAGE_ENDPOINT", "").strip()
    OBJECT_STORAGE_BUCKET: str = os.environ.get("OBJECT_STORAGE_BUCKET", "").strip()
    OBJECT_STORAGE_ACCESS_KEY: str = os.environ.get("OBJECT_STORAGE_ACCESS_KEY", "").strip()
    OBJECT_STORAGE_SECRET_KEY: str = os.environ.get("OBJECT_STORAGE_SECRET_KEY", "").strip()
    LOCAL_STORAGE_DIR: str = os.environ.get(
        "LOCAL_STORAGE_DIR",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "private_storage")),
    )


settings = Settings()
