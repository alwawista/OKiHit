from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = Field(default="local", alias="APP_ENV")
    app_base_url: str = Field(default="http://localhost:8000", alias="APP_BASE_URL")
    secret_key: str = Field(alias="SECRET_KEY")
    admin_token: str = Field(alias="ADMIN_TOKEN")
    web_host: str = Field(default="0.0.0.0", alias="WEB_HOST")
    web_port: int = Field(default=8000, alias="WEB_PORT")

    database_url: str = Field(alias="DATABASE_URL")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_webhook_secret: str = Field(default="", alias="TELEGRAM_WEBHOOK_SECRET")
    telegram_bot_username: str = Field(default="", alias="TELEGRAM_BOT_USERNAME")
    # SOCKS/HTTP proxy for outbound Telegram Bot API calls (e.g. socks5://127.0.0.1:9050 for Tor).
    telegram_proxy_url: str = Field(default="", alias="TELEGRAM_PROXY_URL")

    ok_group_id: str = Field(default="", alias="OK_GROUP_ID")
    ok_application_id: str = Field(default="", alias="OK_APPLICATION_ID")
    ok_application_key: str = Field(default="", alias="OK_APPLICATION_KEY")
    ok_application_secret_key: str = Field(default="", alias="OK_APPLICATION_SECRET_KEY")
    ok_access_token: str = Field(default="", alias="OK_ACCESS_TOKEN")
    ok_webhook_secret: str = Field(default="", alias="OK_WEBHOOK_SECRET")
    ok_webhook_url: str = Field(default="", alias="OK_WEBHOOK_URL")
    ok_api_base_url: str = Field(default="https://api.ok.ru/fb.do", alias="OK_API_BASE_URL")
    ok_oauth_redirect_url: str = Field(default="", alias="OK_OAUTH_REDIRECT_URL")
    ok_birthday_scan_hour: int = Field(default=9, alias="OK_BIRTHDAY_SCAN_HOUR")

    vk_group_id: str = Field(default="", alias="VK_GROUP_ID")
    vk_access_token: str = Field(default="", alias="VK_ACCESS_TOKEN")
    vk_secret_key: str = Field(default="", alias="VK_SECRET_KEY")
    vk_confirmation_token: str = Field(default="", alias="VK_CONFIRMATION_TOKEN")
    vk_api_version: str = Field(default="5.199", alias="VK_API_VERSION")
    vk_oauth_redirect_url: str = Field(default="", alias="VK_OAUTH_REDIRECT_URL")
    show_payment_url_in_chat: bool = Field(default=False, alias="SHOW_PAYMENT_URL_IN_CHAT")

    yoomoney_wallet: str = Field(default="", alias="YOOMONEY_WALLET")
    yoomoney_notification_secret: str = Field(default="", alias="YOOMONEY_NOTIFICATION_SECRET")
    yoomoney_success_url: str = Field(default="", alias="YOOMONEY_SUCCESS_URL")

    yandex_folder_id: str = Field(default="", alias="YANDEX_FOLDER_ID")
    yandex_api_key: str = Field(default="", alias="YANDEX_API_KEY")
    yandex_gpt_model: str = Field(default="yandexgpt/latest", alias="YANDEX_GPT_MODEL")

    gen_api_key: str = Field(default="", alias="GEN_API_KEY")
    gen_api_base_url: str = Field(default="https://api.gen-api.ru/api/v1", alias="GEN_API_BASE_URL")
    suno_network_id: str = Field(default="suno", alias="SUNO_NETWORK_ID")
    suno_model: str = Field(default="v5.5", alias="SUNO_MODEL")

    provider_name: str = Field(default="", alias="PROVIDER_NAME")
    provider_inn: str = Field(default="", alias="PROVIDER_INN")
    offer_url: str = Field(default="", alias="OFFER_URL")
    privacy_policy_url: str = Field(default="", alias="PRIVACY_POLICY_URL")

    song_storage_path: str = Field(default="./storage/songs", alias="SONG_STORAGE_PATH")
    referral_reward_rub: int = Field(default=100, alias="REFERRAL_REWARD_RUB")
    referral_reward_hold_days: int = Field(default=7, alias="REFERRAL_REWARD_HOLD_DAYS")
    referral_min_payout_rub: int = Field(default=500, alias="REFERRAL_MIN_PAYOUT_RUB")
    referral_monthly_reward_limit: int = Field(default=30, alias="REFERRAL_MONTHLY_REWARD_LIMIT")

    @property
    def song_storage_dir(self) -> Path:
        path = Path(self.song_storage_path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def public_offer_url(self) -> str:
        return self.offer_url or f"{self.app_base_url.rstrip('/')}/legal/offer.html"

    @property
    def public_privacy_policy_url(self) -> str:
        return self.privacy_policy_url or f"{self.app_base_url.rstrip('/')}/legal/privacy.html"

    @property
    def ok_group_url(self) -> str:
        if self.ok_group_id:
            return f"https://ok.ru/group/{self.ok_group_id}"
        return self.app_base_url.rstrip("/")

    @property
    def telegram_webhook_url(self) -> str:
        return f"{self.app_base_url.rstrip('/')}/telegram/webhook"

    def build_telegram_deep_link(self, start_payload: str) -> str:
        username = self.telegram_bot_username.lstrip("@")
        return f"https://t.me/{username}?start={start_payload}"

    @property
    def ok_oauth_callback_url(self) -> str:
        return self.ok_oauth_redirect_url or f"{self.app_base_url.rstrip('/')}/ok/oauth/callback"

    @property
    def vk_community_url(self) -> str:
        if self.vk_group_id:
            return f"https://vk.com/club{self.vk_group_id.lstrip('-')}"
        return self.app_base_url.rstrip("/")

    @property
    def vk_bot_chat_url(self) -> str:
        if self.vk_group_id:
            return f"https://vk.com/im?sel=-{self.vk_group_id.lstrip('-')}"
        return self.vk_community_url

    @property
    def is_russia_day_campaign_active(self) -> bool:
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
