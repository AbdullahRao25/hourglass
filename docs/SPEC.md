# Build: Team Hours Reporter (Windows desktop app)

> Original specification, saved 1 December 2026. Decisions agreed after the spec are listed at the end.

## Goal

Build a Windows desktop app that I use every week to turn my team's hours submissions into a weekly Excel report, with no AI involved. It must run fully offline on my laptop, remember my team and our working-hours rules, read messy submissions reliably, do every calculation itself, and keep a history.

**Before writing any code:** read this whole spec, propose the architecture and a milestone plan, and ask me about anything unclear. Then build one milestone at a time, running the tests at each step.

## Tech stack

Use this unless you have a strong reason not to (tell me if so):

- Python 3.12 + PySide6 for the UI
- SQLite for storage (database in `%APPDATA%\TeamHoursReporter\`)
- XlsxWriter for Excel output (its `write_formula(..., value=...)` lets each formula carry a cached result, so numbers also show in Outlook/phone previews that don't recalculate)
- reportlab for PDF, pywin32 for Outlook
- pytest for tests
- PyInstaller to package it as a Windows `.exe` with Desktop and Start-menu shortcuts. I must not need Python or a terminal to run it.
- No internet access and no AI/LLM calls at runtime. All parsing is rule-based.

## Rules the app must remember

These are pre-filled and editable in Settings:

- Standard day = **7.5 hours**. Standard week = **5 days (Mon–Fri) = 37.5 hours**.
- The reporting week runs **Monday–Sunday**. Default to the most recently completed week, but let me pick any week.
- Team, pre-loaded in this order: **Muhammad Awwab Riaz, Moaiz, Danish Ali, Salman, Zubair, Abdullah**.

## Calculations

For each person:

- Overtime (Days) = Overtime Hours ÷ 7.5
- Total Hours = (Working Days + Paid Leave Days) × 7.5 + Overtime Hours
- Total Days = Total Hours ÷ 7.5
- Total (Days + Hours) as text, e.g. "6 days 3.8 hrs". Show "6 days" when there's no remainder.

Paid leave counts towards the totals but is never overtime. Avoid floating-point artefacts: 45 ÷ 7.5 must come out as exactly "6 days", not "5 days 7.5 hrs". Round displayed values to 2 dp.

## The submission template

```
Name : Abdullah
Working days : 5
Paid Leaves: 1
Overtime : 1.5 hour
Total days including overtime & Paid leaves : 5 Days 1.5 hours
```

The "Total" line is the person's own sum. The app always calculates the total itself from the other fields and uses the submitted total **only to cross-check**.

## Screens

1. **This Week**
   - A week picker.
   - A large paste box that takes one or many submissions at once (e.g. a whole WhatsApp, Slack or email thread). Also allow dragging in `.txt` files.
   - A "Read submissions" button.
   - An editable review table with one row per person and a status for each row.
   - A missing-submissions panel.
   - Buttons: Generate Excel, Generate PDF, Email via Outlook.
   - I can add or edit a row by hand.
2. **History**: past weeks and monthly summaries (see Features).
3. **Team**: the roster, aliases and leave balances.
4. **Settings**: rules, folders, email recipients and learned label mappings.

## Parsing and edge cases (the most important part)

**Principle: never guess silently.** Every parsed row gets a status:

- **Green (OK)**: parsed cleanly, and the submitted total matches or wasn't given.
- **Amber (Interpreted)**: the app made a reasonable interpretation. Show a plain-English note of what it assumed, and let me accept, change or undo it.
- **Red (Needs attention)**: can't be resolved safely. I must fix it before a report can be generated.

Every amber note, and every red item I resolve, is written into the Notes section of the report.

The app must handle at least the following.

### Structure and format

- **All fields on one line**, e.g. `Name: Zubair Working days: 5 Paid Leaves: 0 Overtime: 2.5 days Total days including overtime & Paid leaves: 7.5 Days`.
- **Several people pasted together**, with or without blank lines between them. Split on each Name field.
- **Chat noise**: WhatsApp/Slack timestamps and sender prefixes such as `[01/12/2026, 09:14] Moaiz:`, greetings, emojis, bullets, `*bold*` markers, signatures, "Sent from my iPhone" and forwarded-message headers.
- **Label variations** in any case, with or without a colon, and using `:`, `-` or `=` as the separator:
  - Name / Employee
  - Working days / Days worked / Days / WD
  - Paid leave / Paid leaves / PL / Leave / Holiday / Annual leave
  - Overtime / Over time / OT / Extra hours
  - Total / Total days / Grand total
- **No Name line**: if the chat sender prefix is a team member, use that name and mark the row amber.
- **Fields in any order, or missing:**
  - Missing Paid Leave or Overtime is taken as 0 (amber).
  - Missing Total is fine; there's just nothing to cross-check.
  - Missing Working days is red.
- **Unrecognised label**: let me map it to a field once, and remember the mapping from then on (stored in Settings).

### Names

- Match names to the roster case-insensitively, using aliases and fuzzy matching (typos, first name only, "M. Awwab", "Awwab Riaz").
  - Confident match: amber note.
  - Two possible matches: red, with a dropdown to choose.
- **Unknown name**: red, with two options: map it to an existing member (saving the alias) or add a new member.
- **Same person twice** in one paste or week: show both entries and keep the latest by default. The row stays red until I confirm.

### Numbers and units

- Accept these number forms:
  - `1.5`, `1,5`
  - `1/2`, `1 1/2`
  - words: "one", "half day", "one and a half"
  - nil / none / N/A / `-` (all read as 0)
- **Overtime can be in hours or days:**
  - `7.5 hrs`, `1 day`, `2.5 days`, `1h30m`, `1:30`, `90 mins`
  - `1 day / 7.5 hrs`: both are given, so check they agree.
  - No unit: assume hours (amber).
- **Paid leave can be in days or hours**: `3.75 hrs` = 0.5 day. Allow half days.
- **Working days given as a date range**, e.g. `23 - 29 (November)`, `5 from (23nov - 27nov)`, `Mon–Fri`:
  - An explicit number always wins.
  - Otherwise count the weekdays (Mon–Fri) in the range, capped at 5, and note that weekend days are covered by the overtime field (amber).
  - Infer the year from the selected week. Dates outside the selected week are red.
- **Submitted total in mixed forms**: "6 days and 4.5 hours", "5 Days 1.5 hours", "6.87 days", "7.5 Days", "51.5 hours", and the bare shorthand "5.18".
  - Read a bare number as decimal days first.
  - If that doesn't match, try "days.hours" shorthand (5.18 = 5 days 1.8 hrs). Only use this when the hours part is less than 7.5.

### Cross-check and reconciliation

After calculating, compare with the submitted total (tolerance ±0.05 hours). If they differ, test these alternative readings:

- a) **Working days already include the paid leave**, e.g. "Working days 5, Paid leave 1, Total 5 days 1.5 hrs" means 4 days worked + 1 day leave.
- b) **Overtime written as hours.minutes**: 11.30 = 11 h 30 m.
- c) **Overtime given in days** rather than hours.
- d) **Total written in "days.hours" shorthand.**

What to do with the results:

- **Exactly one reading reconciles**: apply it, mark the row amber with a note, and offer a one-click Undo.
- **None reconcile**: red, showing both figures ("Submitted 49.5 h, calculated 48.8 h"), with a one-click "Use calculated" button and editable cells.

### Sanity checks

These are amber warnings, not blockers:

- Working days above 5. If overtime is empty, suggest moving the extra days into overtime.
- Working days + paid leave above 5 (when reading a doesn't explain it).
- Overtime above 20 hours in a week.
- Any negative number.
- Zero working days and no leave.

## Test fixtures: real submissions (must give these results)

**1.**
```
Name : Muhammad Awwab Riaz
Working days : 23 - 29 (November)
Paid Leaves: 0
Overtime : 1 day /  7.5 hrs
```

**2.**
```
Name : Moaiz
Working days : 5 from (23nov - 27nov)
Paid Leaves: 0
Overtime : 11.3 hours
Total days including overtime & Paid leaves : 6 days and 4.5 hours
```

**3.**
```
Name : Danish Ali
Working days : 4 days
Paid Leaves: 1
Overtime : 1.8 hour
Total days including overtime & Paid leaves : 5.18
```

**4.**
```
Name : Salman
Working days : 5
Paid Leaves: 0
Overtime : 14 hours
Total days including overtime & Paid leaves : 6.87 days
```

**5.**
```
Name: Zubair Working days: 5 Paid Leaves: 0 Overtime: 2.5 days Total days including overtime & Paid leaves: 7.5 Days
```

**6.**
```
Name : Abdullah
Working days : 5
Paid Leaves: 1
Overtime : 1.5 hour
Total days including overtime & Paid leaves : 5 Days 1.5 hours
```

Expected results (week 23–29 Nov 2026):

| Person | Working Days | Paid Leave | OT Hours | Total Hours | Total (Days + Hours) | Status |
|---|---|---|---|---|---|---|
| Muhammad Awwab Riaz | 5 | 0 | 7.5 | 45 | 6 days | Amber: date range = 5 weekdays; weekend covered by 1 OT day |
| Moaiz | 5 | 0 | 11.3 | 48.8 | 6 days 3.8 hrs | Red: submitted 49.5 h ≠ calculated 48.8 h; no reading reconciles |
| Danish Ali | 4 | 1 | 1.8 | 39.3 | 5 days 1.8 hrs | Green: "5.18" read as 5 days 1.8 hrs |
| Salman | 5 | 0 | 14 | 51.5 | 6 days 6.5 hrs | Green |
| Zubair | 5 | 0 | 18.75 | 56.25 | 7 days 3.75 hrs | Green: OT 2.5 days = 18.75 h |
| Abdullah | 4 | 1 | 1.5 | 39 | 5 days 1.5 hrs | Amber: working days included the leave day (reading a) |

Also paste all six as one block, mixed with WhatsApp prefixes and blank lines removed, and check it gives the same results. Then write at least 30 more messy variants covering every edge case above.

## Excel report (match this layout exactly)

- Sheet named "Weekly Hours". Arial throughout, gridlines off.
- A1: "Weekly Worked Hours Report" (14 pt bold). A2: "Week: 23 – 29 November 2026".
- A4: "Standard hours per day", B4: 7.5. A5: "Standard days per week", B5: 5. Both values in blue font.
- Row 7 headers, navy fill `#1F3864` with white bold text: **Employee | Working Days | Paid Leave (Days) | Overtime (Hours) | Overtime (Days) | Total Hours | Total Days | Total (Days + Hours)**
- One row per person, in roster order.
  - Working Days, Paid Leave and Overtime Hours are values in blue font.
  - The other columns are live Excel formulas referencing `$B$4`, with cached values.
- A Notes section below the table:
  - The formula, in plain words.
  - One line per interpretation or resolved issue.
- **No charts, averages or statistics.** Keep it basic.
- File name: `Weekly_Hours_Report_23-29_Nov_2026.xlsx`, saved in `Documents\Team Hours Reports\` (configurable). Ask before overwriting, and open the folder after saving.

## Extra features

### History and monthly summary

- Save every generated week: inputs, interpretations and notes.
- The History screen lists all weeks. I can open any week to view, edit or regenerate it.
- **Monthly summary**:
  - Pick a month and get one row per person: working days, paid leave, overtime hours and days, total hours and days, and the number of weeks included.
  - Export it to Excel (same styling) and to PDF.
  - A week that spans two months belongs to the month holding most of its Mon–Fri days. Show which weeks are included.
- Editing a past week updates the monthly totals and leave balances.

### PDF export

Same table and notes as the Excel report, A4 landscape, clean layout.

### Email via Outlook

- Create an Outlook **draft** (never send automatically) with:
  - the Excel file attached, plus the PDF if ticked
  - saved To/CC recipients
  - subject "Weekly Hours Report – 23–29 Nov 2026"
  - a short, editable body
- Use classic Outlook via COM. The "new Outlook" for Windows doesn't support automation. If classic Outlook isn't available:
  - open a `mailto:` draft with the subject and body
  - open the report folder so I can attach the file by hand
  - tell me why it fell back

### Missing submissions check

- For the selected week, list active team members who haven't submitted.
- A "Copy reminder" button copies a friendly reminder that includes the blank template, ready to paste into WhatsApp or Slack.
- Warn (but don't block) when generating a report with people missing. Offer to include them as "Not submitted".

### Leave balance tracking

- Per person, store:
  - the annual paid-leave allowance (days)
  - an opening "already used this leave year" figure, since leave was taken before the app existed
- The leave year starts on 1 January by default (editable in Settings).
- Balance = allowance − opening used − paid leave recorded in History this leave year.
- Show balances on the Team screen. Give an amber warning when a submission would take someone below zero.
- Don't add balances to the weekly report. Instead, offer a separate "Leave balances" Excel export.

## Team and Settings

- **Team**:
  - Add, edit and deactivate members. Deactivating keeps their history.
  - Edit aliases, display order and leave allowance.
- **Settings**:
  - Hours per day, days per week and week start day
  - Output folder and email recipients
  - Leave-year start
  - Learned label mappings
- **Backup and restore**:
  - A button that copies the database to a location I choose.
  - An automatic weekly backup.

## Quality bar

- Keep the parser and calculations in a pure-Python module with no UI dependency, with at least 90% test coverage.
- All the fixtures above must pass. Also open each generated Excel file in tests and check its values and formulas.
- The app must never crash on bad input. Show friendly error messages, and keep a log file in `%APPDATA%\TeamHoursReporter\`.
- Deliver:
  - the source code and tests
  - `build_exe.bat`
  - a README covering installation, the weekly workflow, adding team members, and rebuilding the `.exe`

## Milestones

Show me a demo using the fixtures after each one.

1. Parser, calculations and tests
2. Excel report
3. This Week screen
4. Team and Settings screens, storage, and History with monthly summary
5. PDF, Outlook email, missing-submissions check and leave balances
6. Packaging as a `.exe`, plus the README

---

## Decisions agreed on 1 December 2026

**Answers to the open questions**

- Python 3.12 installed per-user via winget; the project uses a `.venv`. Git is used, with a commit at the end of each milestone.
- **Outlook:** this laptop has only the new Outlook (no COM automation). Build the COM draft as specified, plus an `.eml` draft fallback with the Excel/PDF attached. Test whether the new Outlook opens it as an editable draft before relying on it; otherwise use the `mailto:` fallback described above.
- **Public holidays:** no special handling. People enter a public holiday as paid leave, and it reduces their leave balance like any other day.

**Parsing and display**

1. A bare total ("5.18") is read as decimal days, then as days.hours shorthand, during normal parsing (green if either matches). Reading (d) applies to totals written with a "days" unit (e.g. "5.18 days") and makes the row amber. If neither reading of a bare number matches and the number is at least one standard day, it is also tried as hours (amber).
2. Hours.minutes: "11.3" = 11 h 30 m and "11.15" = 11 h 15 m, only tried when the minutes part is under 60.
3. "Unpaid leave" and "Sick leave" are not paid leave; they are flagged as unrecognised labels for mapping.
4. Each saved week keeps the rules it was made with; changing Settings affects new weeks only.
5. Week start setting moves the reporting window; "weekdays" always means Mon–Fri.
6. Weeks crossing a month or leave-year boundary belong to the one holding most of their Mon–Fri days.
7. Week across two months: A2 "30 November – 6 December 2026"; file `Weekly_Hours_Report_30_Nov-6_Dec_2026.xlsx`.
8. "Not submitted" rows: name, blank figures, "Not submitted" in the last column, no formulas.
9. Drafts save as you go; History shows them as "Draft" until generated.
10. "Latest" duplicate = later in the paste, or later chat timestamp when present.

**Backups and packaging**

11. Automatic weekly backup to `%APPDATA%\TeamHoursReporter\backups\` (keep 12); the folder can be pointed at OneDrive in Settings.
12. PyInstaller one-folder build, installed to `%LOCALAPPDATA%\Programs\TeamHoursReporter` with Desktop and Start-menu shortcuts; no admin rights needed.
