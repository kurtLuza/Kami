import csv
import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .models import RuleSettings, Site
from .rules import calculate
from .seed import WORK_DATE, seed
from .timeutil import clock, hours, parse_time, to_minutes


def _site_id(request):
    value = request.GET.get("site", "")
    return int(value) if value.isascii() and value.isdigit() and len(value) < 10 else None


def _page(request, name, rows, per_page):
    site_id = _site_id(request)
    every = services.evaluate_all()
    rules = RuleSettings.load()
    payroll_rules = rules.to_rules()
    on_time_until = payroll_rules.shift_start + payroll_rules.grace_minutes
    page = Paginator(rows(every, site_id), per_page).get_page(request.GET.get("page"))
    on_page = {f"row-{ev.record.pk}": ev for ev in page}
    notices = []
    for message in messages.get_messages(request):
        ev = on_page.get(message.extra_tags)
        if ev:
            ev.notice = message
        else:
            notices.append(message)
    context = {
        "active": name,
        "notices": notices,
        "page": page,
        "total_count": len(every),
        "pending_count": sum(ev.status == "pending" for ev in every),
        "ready_count": sum(ev.status != "pending" for ev in every),
        "sites": Site.objects.order_by("name"),
        "site_id": site_id,
        "rules": rules,
        "on_time_until": datetime.time(*divmod(min(on_time_until, 1439), 60)),
        # Paid minutes of a full, on-time shift, from the same engine that pays it.
        "shift_minutes": calculate(payroll_rules.shift_start, payroll_rules.shift_end, payroll_rules).regular,
        "work_date": WORK_DATE,
    }
    return render(request, f"attendance/{name}.html", context)


def _in_site(evaluations, site_id):
    return [ev for ev in evaluations if not site_id or ev.record.employee.site_id == site_id]


def attendance(request):
    return _page(request, "attendance", _in_site, 8)


def exceptions(request):
    def pending(evaluations, site_id):
        return [ev for ev in _in_site(evaluations, site_id) if ev.status == "pending"]

    return _page(request, "exceptions", pending, 4)


def payroll(request):
    def everyone(evaluations, site_id):
        return evaluations

    return _page(request, "payroll", everyone, 8)


def _safe(cell):
    text = str(cell)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def payroll_csv(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="kami-payroll-{WORK_DATE}.csv"'
    writer = csv.writer(response)
    writer.writerow(
        ["code", "employee", "site", "date", "clock_in", "clock_out", "late_min", "ot_min",
         "regular_min", "payable_min", "payable_hours", "status"]
    )
    for ev in services.evaluate_all():
        if ev.status == "pending":
            continue
        employee = ev.record.employee
        row = [
            employee.code, employee.name, employee.site.name, ev.record.date, clock(ev.clock_in),
            clock(ev.clock_out), ev.result.late, ev.ot, ev.regular, ev.payable, hours(ev.payable), ev.status,
        ]
        writer.writerow([_safe(cell) for cell in row])
    return response


def _tag(record):
    return f"row-{record.pk}"


def _back(request, record=None):
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("attendance")
    # Land on the row that was acted on instead of the top of the page.
    return redirect(f"{target.split('#')[0]}#record-{record.pk}" if record else target)


def _record(pk):
    return services.records().filter(pk=pk).first()


def _gone(request):
    messages.error(request, STALE)
    return _back(request)


STALE = "The data changed or was reset after this page loaded. Check the current values and try again."


@require_POST
def punches(request):
    """Save the edited rows of one attendance page. Each row is checked on its own."""
    records = {str(record.pk): record for record in services.records()}
    changed, stale, last = 0, False, None
    for key in request.POST:
        if not key.startswith("in-"):
            continue
        pk = key[3:]
        # What was typed, against what this page displayed when it loaded.
        typed = tuple(request.POST.get(f"{name}-{pk}", "").strip() for name in ("in", "out"))
        shown = tuple(request.POST.get(f"shown-{name}-{pk}", "") for name in ("in", "out"))
        if typed == shown:
            continue
        record = records.get(pk)
        if not record or shown != (clock(record.effective_in), clock(record.effective_out)):
            stale = True
            continue
        last = record
        try:
            clock_in, clock_out = (parse_time(value) for value in typed)
        except ValueError as error:
            messages.error(request, f"{record.employee.name}: {error} Not saved.", extra_tags=_tag(record))
            continue
        if services.set_punches(record, clock_in, clock_out):
            changed += 1
            messages.success(request, f"{record.employee.name}: saved and recalculated.", extra_tags=_tag(record))
    if stale:
        messages.error(request, STALE)
    if not (changed or stale or last):
        messages.info(request, "Nothing changed, so nothing was saved.")
    return _back(request, last)


@require_POST
def decide(request, pk):
    record = _record(pk)
    if not record:
        return _gone(request)
    try:
        services.decide(
            record,
            request.POST.get("flag", ""),
            request.POST.get("action", ""),
            request.POST.get("reason", ""),
            shown_minutes=request.POST.get("minutes", ""),
        )
    except services.DecisionError as error:
        messages.error(request, f"{record.employee.name}: {error}", extra_tags=_tag(record))
    else:
        if services.evaluate(_record(pk)).status == "pending":
            note = "decision saved. Another problem on this record still needs one."
        else:
            note = "decision saved. See the result on the Payroll page."
        messages.success(request, f"{record.employee.name}: {note}", extra_tags=_tag(record))
    return _back(request, record)


@require_POST
def adjust(request, pk):
    record = _record(pk)
    if not record:
        return _gone(request)
    try:
        clock_in = parse_time(request.POST.get("in"))
        clock_out = parse_time(request.POST.get("out"))
        services.adjust(record, clock_in, clock_out, request.POST.get("reason", ""))
    except (ValueError, services.DecisionError) as error:
        messages.error(request, f"{record.employee.name}: {error} Not saved.", extra_tags=_tag(record))
    else:
        ev = services.evaluate(_record(pk))
        outcome = "still needs a decision" if ev.status == "pending" else "ready for payroll"
        messages.success(request, f"{record.employee.name}: times corrected, {outcome}.", extra_tags=_tag(record))
    return _back(request, record)


@require_POST
def reopen(request, pk):
    record = _record(pk)
    if not record:
        return _gone(request)
    services.reopen(record)
    messages.success(request, f"{record.employee.name}: reopened.", extra_tags=_tag(record))
    return _back(request, record)


@require_POST
def reset(request):
    seed(reset=True)
    messages.success(request, "Sample data and default rules restored.")
    return redirect("attendance")
