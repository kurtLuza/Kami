import datetime
import re
from decimal import ROUND_HALF_UP, Decimal

_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


def to_minutes(value):
    return None if value is None else value.hour * 60 + value.minute


def parse_time(text):
    """'' -> None; 'H:MM' -> time; anything else raises ValueError."""
    text = (text or "").strip()
    if not text:
        return None
    match = _TIME.fullmatch(text)
    if not match:
        raise ValueError(f"'{text[:10]}' is not a time. Use 24-hour H:MM, like 9:14 or 18:45.")
    return datetime.time(int(match[1]), int(match[2]))


def clock(value):
    return "" if value is None else f"{value.hour}:{value.minute:02d}"


def hours(minutes):
    text = str((Decimal(minutes) / 60).quantize(Decimal("0.01"), ROUND_HALF_UP))
    return text[:-1] if text.endswith("0") else text


def duration(minutes):
    """Plain reading for people: 14 min, 8 hrs, 2 hrs 30 min."""
    whole, rest = divmod(int(minutes), 60)
    if not whole:
        return f"{rest} min"
    text = "1 hr" if whole == 1 else f"{whole} hrs"
    return f"{text} {rest} min" if rest else text


def parse_shift(clock_in_text, clock_out_text):
    """Parse a typed pair. A clock-out that is not after the clock-in is refused, not saved."""
    clock_in, clock_out = parse_time(clock_in_text), parse_time(clock_out_text)
    if clock_in and clock_out and clock_out <= clock_in:
        message = f"Clock-out {clock(clock_out)} is not after clock-in {clock(clock_in)}. Overtime into the next day is not allowed."
        if clock_out.hour < 12:
            later = clock_out.replace(hour=clock_out.hour + 12)
            if later > clock_in:
                message += f" Times are 24-hour: for the afternoon, type {clock(later)}."
        raise ValueError(message)
    return clock_in, clock_out
