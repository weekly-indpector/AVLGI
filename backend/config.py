"""Configuration loader for AVLGI (supports LOCAL and AWS modes)."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv()


class Settings:
    APP_MODE: str = os.getenv("APP_MODE", "LOCAL").upper()
    API_HOST: str = os.getenv("API_HOST", "127.0.0.1")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))

    DATA_DIR: Path = Path(os.getenv("LOCAL_DATA_DIR", str(BASE_DIR / "data")))
    if not DATA_DIR.is_absolute():
        DATA_DIR = (BASE_DIR / DATA_DIR).resolve()

    UPLOADS_DIR: Path = Path(os.getenv("LOCAL_UPLOADS_DIR", str(DATA_DIR / "uploads")))
    if not UPLOADS_DIR.is_absolute():
        UPLOADS_DIR = (BASE_DIR / UPLOADS_DIR).resolve()

    LOCAL_AUTH_SECRET: str = os.getenv(
        "LOCAL_AUTH_SECRET", "avlgi-local-dev-secret-change-in-prod"
    )

    AWS_REGION: str = os.getenv("AWS_REGION", "ap-south-1")
    COGNITO_USER_POOL_ID: str = os.getenv("COGNITO_USER_POOL_ID", "")
    COGNITO_APP_CLIENT_ID: str = os.getenv("COGNITO_APP_CLIENT_ID", "")
    DYNAMODB_USERS_TABLE: str = os.getenv("DYNAMODB_USERS_TABLE", "AVLGI_Users")
    DYNAMODB_WINGS_TABLE: str = os.getenv("DYNAMODB_WINGS_TABLE", "AVLGI_Wings")
    DYNAMODB_EVENTS_TABLE: str = os.getenv("DYNAMODB_EVENTS_TABLE", "AVLGI_Events")
    S3_BUCKET_NAME: str = os.getenv("S3_BUCKET_NAME", "avlgi-assets-demo")
    STEP_FUNCTION_ARN: str = os.getenv("STEP_FUNCTION_ARN", "")
    CLOUDWATCH_LOG_GROUP: str = os.getenv("CLOUDWATCH_LOG_GROUP", "/aws/lambda/avlgi")

    @property
    def is_aws(self) -> bool:
        return self.APP_MODE == "AWS"


settings = Settings()
