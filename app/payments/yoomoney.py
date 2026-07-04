import hashlib
import hmac
from decimal import Decimal
from urllib.parse import quote, urlencode
from uuid import UUID

from app.config import get_settings
from app.payments.packs import PACKS

QUICKPAY_URL = "https://yoomoney.ru/quickpay/confirm.xml"


def is_yoomoney_configured() -> bool:
    settings = get_settings()
    return bool(settings.yoomoney_wallet.strip() and settings.yoomoney_notification_secret.strip())


def build_short_payment_url(order_id: UUID) -> str:
    settings = get_settings()
    return f"{settings.app_base_url.rstrip('/')}/pay/{order_id}"


def build_label(
    *,
    provider: str,
    provider_user_id: str,
    pack_id: str,
    order_id: UUID | None = None,
) -> str:
    parts = [provider, provider_user_id, pack_id]
    if order_id:
        parts.append(str(order_id))
    return ":".join(parts)


def parse_label(label: str) -> tuple[str, str, str, UUID | None]:
    parts = label.split(":")
    if len(parts) < 2:
        raise ValueError(f"Invalid YuMoney label: {label}")
    if len(parts) == 2:
        return "ok", parts[0], parts[1], None
    if len(parts) == 3:
        order_id = UUID(parts[2]) if parts[2] else None
        return "ok", parts[0], parts[1], order_id
    order_id = UUID(parts[3]) if parts[3] else None
    return parts[0], parts[1], parts[2], order_id


def build_payment_url(
    *,
    provider: str,
    provider_user_id: str,
    pack_id: str,
    order_id: UUID | None = None,
) -> str:
    settings = get_settings()
    pack = PACKS[pack_id]
    params = {
        "receiver": settings.yoomoney_wallet,
        "quickpay-form": "shop",
        "targets": f"OKiHit: {pack.title}",
        "sum": f"{pack.price_rub:.2f}",
        "label": build_label(
            provider=provider,
            provider_user_id=provider_user_id,
            pack_id=pack_id,
            order_id=order_id,
        ),
    }
    if settings.yoomoney_success_url:
        params["successURL"] = settings.yoomoney_success_url
    return f"{QUICKPAY_URL}?{urlencode(params)}"


def verify_notification_signature(params: dict[str, str]) -> bool:
    settings = get_settings()
    received_sign = params.get("sign", "")
    if not received_sign:
        return False

    filtered = {key: value for key, value in params.items() if key != "sign"}
    sign_string = "&".join(
        f"{key}={quote(str(value), safe='')}" for key, value in sorted(filtered.items())
    )
    expected = hmac.new(
        settings.yoomoney_notification_secret.encode("utf-8"),
        sign_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, received_sign)


def parse_amount(params: dict[str, str]) -> Decimal:
    return Decimal(str(params.get("amount", "0")))
