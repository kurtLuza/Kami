# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv sync                                   # install
uv run python manage.py migrate && uv run python manage.py seed
uv run python manage.py runserver
uv run python manage.py test attendance   # all tests
uv run python manage.py test attendance.tests.test_rules.CalculateTests.test_grace_boundary
uv run python manage.py seed --reset      # restore sample data and default rules
uv export --no-hashes --no-emit-project -o requirements.txt   # after changing dependencies; Render installs from it
```

No linter is configured. With `.venv` activated, plain `python manage.py …` also works.

Do not add a `.python-version` file: the owner's pyenv prompt hook then puts pyenv's `python` ahead of `.venv`. The version is pinned in `pyproject.toml` and `render.yaml`.

The owner runs the dev server. Do not start it unless asked.

## Architecture

Django 5.2, one app (`attendance`), SQLite, deployed to Render with `render.yaml`.

- `rules.py` is pure Python: punches plus rules (minutes from midnight) give late, early, OT, regular minutes and flags.
- `services.py` applies manager decisions to those results. **Nothing calculated is stored.** A `Decision` counts only while the flag still has the same number of minutes, so rule or punch changes reopen it.
- `AttendanceRecord` keeps original punches; a manager correction goes in `adjusted_*` with a reason. A new punch (Attendance page or admin) overwrites the originals and clears decisions.
- `views.py` and templates only display and post; rules are edited in the admin.
- The demo database is shared, so forms post what the page showed and the server refuses a mismatch: `shown-in-*`/`shown-out-*` on Attendance, `minutes` on decision buttons. Keep this when changing those forms.
- `seed.py` holds the sample records and the limited `demo` admin account. Its password comes from the `DEMO_PASSWORD` env var (or is set by hand with `changepassword demo`); never put it in the code or the UI; several tests depend on specific sample names.
- Front-end conventions: `docs/frontend-architecture.md`. The only JavaScript is `static/attendance/rows.js` (disables unchanged rows' Save button); pages must still work without it.
- Design and assumptions: `.claude/superpowers/specs/`. Submission text: `docs/SUBMISSION.md`.

## What this project is

A candidate exercise for KAMI Workforce: a prototype of a timekeeping exception-review and payroll workflow. Source brief (outside the repo): `~/Downloads/KAMI_Customization_Prototype_Candidate_Exercise.pdf`.

- Deliverable is a browser app at a URL, testable with no install or local run.
- Recommended time cap is 3 hours. It does not need to be production-ready.
- In a follow-up interview a rule may be changed live (e.g. overtime rounds *up* to 30 min once 15 qualifying minutes are completed), so rule values and rounding behaviour must be easy to change.

## Client rules

Context: about 500 employees across multiple sites. Shift 9:00 AM–6:00 PM with a 1-hour unpaid lunch (8 payable hours).

- Arrival after 9:10 is late. Up to 9:10 is grace, with no deduction.
- Once late, deduct **all** minutes from 9:00, not only those past the grace period.
- Overtime counts only after 6:30 PM, rounded **down** to 30 minutes.
- Managers review attendance exceptions (late, missing clock-out, unusual overtime) and can approve, reject or adjust them before payroll.
- Approved adjustments produce the final payable hours passed to KAMI Payroll.

Reference cases from the brief:

| Clock in | Clock out | Late | OT | Exception | Payable |
|---|---|---|---|---|---|
| 9:07 | 18:45 | 0 | 0 | none | 8.0 h |
| 9:14 | 19:12 | 14 min | 30 min | Late | 8.27 h |
| 8:55 | missing | – | – | Missing Out | Pending |

## Required in the prototype

1. Sample attendance for 10–20 employees, preferably with editable times.
2. Automatic late minutes, overtime and payable hours.
3. Exception flags with manager approve / reject / adjust.
4. Final payroll output table of approved results.

## Unspecified by the client

Document an assumption for each of these, and list it as a question for the client, since the submission requires both: early departure (e.g. in 9:08, out 5:50 PM), a manager editing a clock-in across the grace threshold (e.g. 9:14 to 9:05), and what counts as "unusual" overtime.

The submission also needs a short solution/workflow description, the AI tools used and the time spent. Grading weights: requirement understanding 30%, payroll logic 25%, UX/workflow 20%, edge cases 15%, completeness 10%.
