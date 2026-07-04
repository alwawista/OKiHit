import os


def configure_test_settings() -> None:
    os.environ.setdefault("SECRET_KEY", "test")
    os.environ.setdefault("ADMIN_TOKEN", "test")
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    os.environ.setdefault("YOOMONEY_WALLET", "410010000000000")
    os.environ.setdefault("YOOMONEY_NOTIFICATION_SECRET", "secret")
    from app.config import get_settings

    get_settings.cache_clear()
