# KAMI timekeeping exception review: design

## Intent

A candidate exercise for KAMI Workforce. An evaluator opens a URL and, without installing anything, tests how attendance becomes approved payable hours. The manager should only have to deal with exceptions, because the client has about 500 employees.

Graded on: requirement understanding 30%, payroll logic 25%, UX/workflow 20%, edge cases 15%, completeness 10%. Time cap about 3 hours. In a follow-up interview a rule may be changed live.

**Goals:** correct payroll math with tests; a clear exception workflow; rules changeable without code.
**Non-goals:** production hardening, real logins or roles on the main screens, overnight shifts, multiple shift patterns, weekends/holidays, multiple days or pay periods, bulk actions, a real KAMI Payroll integration.
**Anti-goals:** the manager reading every row; a number on screen nobody can explain; a decision that silently changes pay.

## Approaches

| Approach | Trade-off |
|---|---|
| Plain HTML + JavaScript, static hosting | Fastest and instant to load; no shared or saved data, no admin |
| React + Vite | Cleaner screens; extra build step, still no admin |
| **Django + HTML templates (chosen)** | Admin and saved data; needs a server |

The project owner chose Django because they want the admin.

## Constraints and stack

- Python 3.12 managed with `uv`; Django 5.2 LTS; SQLite; server-rendered templates; hand-written CSS, little or no JavaScript.
- Hosted on Render's free tier with gunicorn and WhiteNoise. It sleeps when idle and its disk is wiped on restart.
- Time zone `Asia/Manila` (assumption). Times are same-day wall-clock times, whole minutes.

## Deployment

Deploy a skeleton app first, before the features, so a hosting problem shows up early. The builder prepares the repo and a `render.yaml`. The project owner holds the GitHub and Render accounts: they create the repository, sign in, create the Render service and share the URL. The builder then checks the live URL.

## Calculation rules

All values below are fields of one `RuleSettings` row.

| Setting | Default |
|---|---|
| shift_start / shift_end | 09:00 / 18:00 |
| lunch_start / lunch_end | 12:00 / 13:00 (assumption) |
| grace_minutes | 10 |
| ot_start | 18:30 |
| ot_block_minutes | 30 |
| ot_round_up_from | blank (always round down) |
| unusual_ot_minutes | 120 (assumption) |

"Paid minutes between A and B" means minutes in that range excluding the lunch window.

- `effective_in` = shift_start if clock_in <= shift_start + grace, otherwise clock_in. So 9:10 is not late, 9:11 is 11 minutes late, and early arrival earns nothing.
- `effective_out` = the earlier of clock_out and shift_end.
- `late` = paid minutes between shift_start and effective_in (capped at the shift).
- `early` = paid minutes between effective_out and shift_end. No grace for leaving early.
- `regular` = paid minutes between effective_in and effective_out, never below 0.
- `raw_ot` = max(0, clock_out - ot_start). Time from 18:00 to 18:30 is never paid.
- `ot` = raw_ot rounded down to the block. If ot_round_up_from is set and the remainder is at least that value, add one block. Example with 15: 14 → 0, 15 → 30, 44 → 30, 45 → 60.
- `payable` = regular + approved ot. Stored and calculated in minutes; shown as hours to 2 decimals.
- Late employees who stay late do not offset lateness with OT.

Reference cases (from the brief): 9:07–18:45 → late 0, OT 0, 8.00 h. 9:14–19:12 → late 14, OT 30, 8.27 h. 8:55 with no clock-out → Pending.

## Exceptions and decisions

The calculation returns flags. Each flag is decided on its own.

| Flag | Raised when | Approve | Reject |
|---|---|---|---|
| Late | late > 0 | deduct the late minutes | waive: pay them back |
| Early departure | early > 0 | deduct | waive: pay them back |
| Unusual OT | ot >= unusual_ot_minutes | pay the OT | OT = 0 |
| Missing clock-in / clock-out | one punch missing | not offered | reject the day: pay 0 |
| No punches | both missing | confirm absence: pay 0 | not offered |
| Invalid times | clock_out <= clock_in | not offered | reject the day: pay 0 |

- Buttons state their effect on pay, e.g. "Approve: deduct 14 min" / "Reject: waive it".
- Reject requires a reason. Approve does not.
- A rejected day pays 0 whatever other flags exist.
- OT below the unusual threshold needs no approval.

**Adjust** is offered on every flagged record. The manager enters corrected clock-in and clock-out plus a required reason. Original punches are kept and shown beside the corrected ones. The record is recalculated from the corrected times and its earlier decisions are removed. So changing 9:14 to 9:05 removes the late flag, and the record becomes ready. An adjustment can itself raise flags, which still need decisions.

**Stale decisions:** each decision stores the flag's minutes. It counts only while the current flag has the same minutes, so a rule change reopens the exceptions it affects.

**Record status:** Ready (no flags), Approved (every flag decided), Pending (any flag undecided). Only Ready and Approved go to payroll.

Every adjustment and decision is written to an audit log shown on the record.

## Screens

1. **Attendance** (`/`): all records for the one sample day, with site filter. Clock-in and clock-out are editable. Saving here simulates a new punch: it replaces the originals and clears that record's adjustment and decisions. Columns match the brief: Employee, Clock In, Clock Out, Late, OT, Exception, Payable, plus Status.
2. **Exceptions** (`/exceptions/`): only Pending records, with site filter and a count. Each card shows the punches, the calculation breakdown, the decision buttons, the adjust form and the history. A record leaves the queue when all its flags are decided.
3. **Payroll** (`/payroll/`): Ready and Approved records with regular, OT and payable hours, totals, and CSV download. Shows how many records are still pending and excluded. Includes a "Decided" section where a manager can reopen a record (clears its decisions).

Every page has a **Reset demo data** button (POST) and a link to the admin.

## Admin

Django admin over sites, employees, attendance records, rule settings and audit log. A public demo staff account is shown on the pages: it can change rule settings and attendance records, view the rest, and cannot manage users. No superuser is created unless credentials are supplied through environment variables. Reset restores the demo account's password, since any logged-in user can change their own. Rule settings are validated (block > 0; round-up value blank or between 1 and the block; start times before end times).

## Sample data

15 employees across 3 sites, one work day, covering: the three brief cases (Maria, John, Anna), exactly 9:10, 9:11, the 9:08–17:50 case from the brief, on-time clean days, unusual OT, missing clock-in, no punches, very late (after lunch), invalid times, and late plus unusual OT together.

Reset reloads sample data, default rules, and clears decisions and the audit log. Seeding on startup happens only when the database is empty.

## Submission notes

The repo gets a `SUBMISSION.md` with: solution and workflow description, the assumptions above, questions for the client, AI tools used and time spent.

Questions for the client include: lunch window and whether it is always unpaid for partial days; grace or rounding for early departure; whether lateness can be offset by staying late; what "unusual" OT means and whether all OT needs approval; which reading of "round up after 15 minutes" is meant; how a corrected punch across the grace line should be treated and who may do it; overnight shifts, rest days and holidays; bulk approval and who approves per site.

## Left to the builder

Visual styling, module layout, template structure, exact sample names and times.
