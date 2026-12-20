
import os


# JWT configuration
SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "dev-only-secret-key-change-before-deployment",
)

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 часа


# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./shop.db",
)
