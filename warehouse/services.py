import re

from django.utils import timezone

from warehouse.models import Location, OccupancyHistory, Pallet

_GENERATED_NUMBER = re.compile(r"^([A-Z]+)-(\d{4})-(\d{4}-\d{2}-\d{2})$")


def _capacity() -> int:
    """Number of storage cells (everything except the transfer point)."""
    return Location.objects.filter(is_transfer_point=False).count()


def update_today_history() -> None:
    """Set today's occupancy snapshot to match the live pallet count."""
    today = timezone.localdate()
    occupied: int = Pallet.objects.count()
    capacity: int = _capacity()
    OccupancyHistory.objects.update_or_create(
        date=today,
        defaults={"occupied_count": occupied, "free_count": capacity - occupied},
    )


def next_alpha(prefix: str) -> str:
    """Increment a bijective base-26 prefix: A -> B -> ... -> Z -> AA -> AB -> ..."""
    chars = list(prefix)
    i = len(chars) - 1
    while i >= 0:
        if chars[i] == "Z":
            chars[i] = "A"
            i -= 1
        else:
            chars[i] = chr(ord(chars[i]) + 1)
            return "".join(chars)
    return "A" + "".join(chars)


def generate_pallet_number() -> str:
    """Return the next pallet number for today: {prefix}-{number}-{YYYY-MM-DD}."""
    today = timezone.localdate()
    date_str: str = today.strftime("%Y-%m-%d")
    suffix: str = f"-{date_str}"
    existing = Pallet.objects.filter(
        pallet_number__endswith=suffix
    ).values_list("pallet_number", flat=True)

    max_alpha: str = ""
    max_num: int = 0
    for pallet_number in existing:
        # Custom numbers may end with the same suffix but not follow the
        # generated format â€” ignore those instead of crashing on int().
        match = _GENERATED_NUMBER.fullmatch(pallet_number)
        if match is None or match.group(3) != date_str:
            continue
        alpha: str = match.group(1)
        num: int = int(match.group(2))
        if (len(alpha), alpha, num) > (len(max_alpha), max_alpha, max_num):
            max_alpha = alpha
            max_num = num

    if max_alpha == "":
        return f"A-0001-{date_str}"
    if max_num < 9999:
        return f"{max_alpha}-{max_num + 1:04d}-{date_str}"
    return f"{next_alpha(max_alpha)}-0001-{date_str}"
