# Time Keeping

A prototype that turns clock-in and clock-out records into approved payable hours. A manager only has to decide the exceptions.

Built with Django 5.2, SQLite and server-rendered templates.

## What it does

1. **Attendance:** 15 sample employees across 3 sites. Edit a time and save that row to recalculate.
2. **Exceptions:** late arrivals, early departures, missing clock-in or clock-out, invalid times and unusual overtime. Approve, reject with a reason, or correct the times. Original punches are kept.
3. **Payroll:** every employee with the manager's decision, plus a CSV of the finished records. Undecided records are left out of the CSV.

## Rules

| Rule | Default |
|---|---|
| Shift | 9:00 to 18:00, lunch 12:00 to 13:00 unpaid |
| Late | After 9:10, then every minute since 9:00 is deducted |
| Early departure | Every minute before 18:00 is deducted |
| Overtime | Counts from 18:30, rounded down to 30 minutes |
| Needs approval | Overtime of 2 hours or more |

Change them in the admin (`/admin/`, **Rule settings**) without touching code. To round overtime up after 15 minutes, set **Round overtime up from** to `15`.

## Try it

| Do this | You should see |
|---|---|
| Open Payroll | Maria has 8.0 hrs |
| Approve John's lateness | 14 min deducted, 8.27 hrs |
| Look at Anna | Pending: no clock-out |
| Fix John's clock-in to 9:05 | Lateness removed, 8.5 hrs |

**Reset demo data** at the bottom of each page restores the samples and default rules. The data is shared by everyone using the same site.

## Run locally

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py seed
uv run python manage.py changepassword demo   # set the admin password
uv run python manage.py runserver
```

Open http://127.0.0.1:8000/.

## Test

```bash
uv run python manage.py test attendance
```

## Deploy

`render.yaml` is a Render Blueprint. During setup, enter a `DEMO_PASSWORD` for the `demo` admin account. On the free plan the site sleeps when idle, so the first visit can take about a minute, and data resets when the service restarts.

## Code layout

- `attendance/rules.py`: the calculation, plain Python.
- `attendance/services.py`: manager decisions applied to the calculation.
- `attendance/views.py`, `templates/`, `static/`: the screens.
- `attendance/seed.py`: sample data.

## Limits

This is a prototype: no logins on the main screens, one work day, no overnight shifts, rest days or holidays, and no live payroll integration.
