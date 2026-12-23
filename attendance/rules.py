"""Pure payroll rules. Times are whole minutes from midnight; no Django imports."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    shift_start: int = 9 * 60
    shift_end: int = 18 * 60
    lunch_start: int = 12 * 60
    lunch_end: int = 13 * 60
    grace_minutes: int = 10
    ot_start: int = 18 * 60 + 30
    ot_block_minutes: int = 30
    ot_round_up_from: int | None = None
    unusual_ot_minutes: int = 120


@dataclass(frozen=True)
class Flag:
    type: str
    minutes: int = 0


@dataclass(frozen=True)
class Result:
    late: int = 0
    early: int = 0
    raw_ot: int = 0
    ot: int = 0
    regular: int = 0
    flags: tuple[Flag, ...] = ()
    computable: bool = True


def _not_computable(flag_type):
    return Result(flags=(Flag(flag_type),), computable=False)


def calculate(clock_in: int | None, clock_out: int | None, rules: Rules) -> Result:
    if clock_in is None and clock_out is None:
        return _not_computable("ABSENT")
    if clock_in is None:
        return _not_computable("MISSING_IN")
    if clock_out is None:
        return _not_computable("MISSING_OUT")
    if clock_out <= clock_in:
        return _not_computable("INVALID")

    def paid(a, b):
        lunch = max(0, min(b, rules.lunch_end) - max(a, rules.lunch_start))
        return max(0, b - a - lunch)

    start, end = rules.shift_start, rules.shift_end
    effective_in = start if clock_in <= start + rules.grace_minutes else clock_in
    effective_out = min(clock_out, end)
    late = paid(start, min(effective_in, end))
    early = paid(max(effective_out, start), end)
    regular = paid(max(effective_in, start), effective_out)

    raw_ot = max(0, clock_out - max(rules.ot_start, clock_in))
    blocks, remainder = divmod(raw_ot, rules.ot_block_minutes)
    if rules.ot_round_up_from is not None and remainder >= rules.ot_round_up_from:
        blocks += 1
    ot = blocks * rules.ot_block_minutes

    flags = []
    if late:
        flags.append(Flag("LATE", late))
    if early:
        flags.append(Flag("EARLY", early))
    if ot and ot >= rules.unusual_ot_minutes:
        flags.append(Flag("UNUSUAL_OT", ot))
    return Result(late, early, raw_ot, ot, regular, tuple(flags))
