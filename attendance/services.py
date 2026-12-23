from dataclasses import dataclass

from django.db import transaction

from .models import AttendanceRecord, AuditLog, Decision, RuleSettings
from .rules import Result, calculate
from .timeutil import clock, duration, to_minutes

LABELS = {
    "LATE": "Late",
    "EARLY": "Left Early",
    "UNUSUAL_OT": "Unusual OT",
    "MISSING_IN": "Missing In",
    "MISSING_OUT": "Missing Out",
    "ABSENT": "No Clock In/Out",
    "INVALID": "Invalid Times",
}


class DecisionError(Exception):
    pass


@dataclass(frozen=True)
class Option:
    action: str
    label: str
    needs_reason: bool


@dataclass
class FlagState:
    type: str
    minutes: int
    label: str
    decision: Decision | None
    options: list[Option]


@dataclass
class Evaluation:
    record: AttendanceRecord
    clock_in: object
    clock_out: object
    result: Result
    flags: list[FlagState]
    status: str  # ready | approved | pending
    regular: int | None = None
    ot: int | None = None
    payable: int | None = None


def _options(flag_type, minutes):
    approve = {
        "LATE": f"Approve: deduct {duration(minutes)}",
        "EARLY": f"Approve: deduct {duration(minutes)}",
        "UNUSUAL_OT": f"Approve: pay {duration(minutes)} OT",
        "ABSENT": "Approve: pay 0 (absent)",
    }.get(flag_type)
    reject = {
        "LATE": f"Reject: pay the {duration(minutes)}",
        "EARLY": f"Reject: pay the {duration(minutes)}",
        "UNUSUAL_OT": "Reject: no OT pay",
        "MISSING_IN": "Reject: pay 0 for the day",
        "MISSING_OUT": "Reject: pay 0 for the day",
        "INVALID": "Reject: pay 0 for the day",
    }.get(flag_type)
    options = []
    if approve:
        options.append(Option("approve", approve, False))
    if reject:
        options.append(Option("reject", reject, True))
    return options


def evaluate(record, rules=None) -> Evaluation:
    rules = rules or RuleSettings.load().to_rules()
    clock_in, clock_out = record.effective_in, record.effective_out
    result = calculate(to_minutes(clock_in), to_minutes(clock_out), rules)
    decisions = {d.flag_type: d for d in record.decisions.all()}

    flags = []
    for flag in result.flags:
        decision = decisions.get(flag.type)
        # A decision only counts while the flag is still for the same number of minutes.
        if decision and decision.minutes != flag.minutes:
            decision = None
        flags.append(FlagState(flag.type, flag.minutes, LABELS[flag.type], decision, _options(flag.type, flag.minutes)))

    if not flags:
        status = "ready"
    elif all(f.decision for f in flags):
        status = "approved"
    else:
        status = "pending"

    ev = Evaluation(record, clock_in, clock_out, result, flags, status)
    if status != "pending":
        actions = {f.type: f.decision.action for f in flags}
        regular, ot = result.regular, result.ot
        if actions.get("LATE") == "reject":
            regular += result.late
        if actions.get("EARLY") == "reject":
            regular += result.early
        if actions.get("UNUSUAL_OT") == "reject":
            ot = 0
        ev.regular, ev.ot, ev.payable = regular, ot, regular + ot
    return ev


def records():
    return (
        AttendanceRecord.objects.select_related("employee__site")
        .prefetch_related("decisions", "logs")
        .order_by("pk")
    )


def evaluate_all(site_id=None) -> list[Evaluation]:
    queryset = records()
    if site_id:
        queryset = queryset.filter(employee__site_id=site_id)
    rules = RuleSettings.load().to_rules()
    return [evaluate(record, rules) for record in queryset]


def log(record, message):
    AuditLog.objects.create(record=record, message=message[:500])


def _times(clock_in, clock_out):
    return f"{clock(clock_in) or '-'} to {clock(clock_out) or '-'}"


@transaction.atomic
def decide(record, flag_type, action, reason="", shown_minutes=None):
    flag = next((f for f in evaluate(record).flags if f.type == flag_type), None)
    option = flag and next((o for o in flag.options if o.action == action), None)
    if not option:
        raise DecisionError("That choice is no longer available for this record. Nothing was saved.")
    if shown_minutes is not None and shown_minutes != str(flag.minutes):
        raise DecisionError("The minutes changed after this page loaded. Check the new figure. Nothing was saved.")
    reason = reason.strip()[:200]
    if option.needs_reason and not reason:
        raise DecisionError("Type a reason before rejecting.")
    Decision.objects.update_or_create(
        record=record,
        flag_type=flag_type,
        defaults={"action": action, "minutes": flag.minutes, "reason": reason},
    )
    log(record, f"{flag.label}: {option.label}" + (f" ({reason})" if reason else ""))


@transaction.atomic
def adjust(record, clock_in, clock_out, reason):
    reason = reason.strip()[:200]
    if not reason:
        raise DecisionError("Type a reason for the correction.")
    before = _times(record.effective_in, record.effective_out)
    record.adjusted_in, record.adjusted_out, record.adjust_reason = clock_in, clock_out, reason
    record.save()
    record.decisions.all().delete()
    log(record, f"Adjusted {before} into {_times(clock_in, clock_out)} ({reason})")


def clear_after_new_punch(record, before):
    record.adjusted_in = record.adjusted_out = None
    record.adjust_reason = ""
    record.save()
    record.decisions.all().delete()
    log(record, f"New punch: {before} replaced by {_times(record.clock_in, record.clock_out)}")


@transaction.atomic
def set_punches(record, clock_in, clock_out):
    if (clock_in, clock_out) == (record.effective_in, record.effective_out):
        return False
    before = _times(record.effective_in, record.effective_out)
    record.clock_in, record.clock_out = clock_in, clock_out
    clear_after_new_punch(record, before)
    return True


@transaction.atomic
def reopen(record):
    if record.decisions.all().delete()[0]:
        log(record, "Reopened: decisions cleared")
