from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Pack:
    id: str
    title: str
    price_rub: Decimal
    hits: int


PACKS: dict[str, Pack] = {
    "pack_1": Pack("pack_1", "Один персональный хит", Decimal("290.00"), 1),
    "pack_3": Pack("pack_3", "3 хита", Decimal("690.00"), 3),
    "pack_10": Pack("pack_10", "10 хитов", Decimal("1490.00"), 10),
}
