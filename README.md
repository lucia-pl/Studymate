# StudyMate

For university students who struggle with scattered deadlines, StudyMate tracks exams and assignments so they can see what to start and how much study time remains.

A local, single-user, offline Python CLI for the Python I group assignment. The runtime and tests use only the Python standard library. On macOS, cron can run the same backup command on a daily schedule.

## Team

| Group number | Members | GitHub repository |
| --- | --- | --- |
| Group 2 | Dingshuang Hou, Jorge Plaza de los Reyes Álvarez, Daniyal Junaid Nainitalwala, Lucia Parreño Legorburo, Latiko Mulugeta Aga | https://github.com/lucia-pl/Studymate.git |

## Install and start

Prerequisites: Python **3.11 or newer** and `uv` available on your PATH. Open a terminal in the project folder (the folder containing `pyproject.toml`). All shell examples below use bash/zsh on macOS/Linux; run them in order in the same session. The first installation may fetch the packaging backend; the application itself is offline. No third-party runtime or test dependencies are installed.

```sh
uv sync --locked
uv run studymate --help
```

Missing data means an empty first run. Successful adds, updates and deletes create the store's parent directories and save immediately. Put a custom **global `--data PATH` before the subcommand**.

## Local settings

StudyMate reads `config.json` from the directory where you run the command. The included file matches the built-in defaults. Missing files and omitted fields use those defaults.

| Setting | Command-line override | `config.json` key | Built-in default |
| --- | --- | --- | --- |
| Record file | `--data PATH` | `data_path` | `data/records.json` |
| Inclusive agenda window | `report agenda --days N` | `agenda_days` | 7 days |
| New exam revision days | `add --revision-days N` | `default_revision_days` | 7 |
| New assignment lead days | `add --lead-days N` | `default_lead_days` | 3 |
| Upcoming task count | `report next --limit N` | `next_limit` | 5 |
| Workload chart | `report workload --chart / --no-chart` | `show_chart` | false |
| Workload statistics | `report workload --stats / --no-stats` | `show_stats` | false |

Run `uv run studymate menu` and choose **9 · Settings**. Use **1–5** to edit values and **6–7** to toggle the workload options. **8** resets the draft to built-in defaults. **9** saves all seven settings to `config.json` and returns to the main menu. **0** or **B** discards the draft. The default data file changes on the next launch. Other saved settings apply immediately. Existing tasks and undo/redo history stay intact. A temporary `--data` override never becomes the saved default automatically.

Explicit options take precedence over settings, which take precedence over built-in defaults. Relative data paths in both the settings and `--data` are relative to the current working directory. Choose a nonempty data file path separate from `config.json`. Counts and days must be JSON integers from 1 to 365, with 0 also allowed for `default_lead_days`. The two workload toggles accept JSON `true` or `false`. Invalid settings stop the command with a filename and an error. Command help remains available.

## Load the samples safely

The sample contains exactly 30 invented items: 15 exams, 15 assignments, five courses, all three statuses, past/near/future deadlines, an already-started distant deadline, and an over-estimate progress case. Its fixed demonstration date is **2026-12-13**. A fresh temporary directory protects any existing runtime data and makes repeated runs independent.

```sh
SM_DIR=$(mktemp -d "${TMPDIR:-/tmp}/studymate-readme.XXXXXX")
cp data/sample.json "$SM_DIR/records.json"
uv run studymate --data "$SM_DIR/records.json" list
uv run studymate --data "$SM_DIR/records.json" report agenda --as-of 2026-12-13 --days 7
uv run studymate --data "$SM_DIR/records.json" report workload
```

Expected: 30 listed records, separate overdue/upcoming groups; the original sample's workload is **127 hours / 20 unfinished items**. Nothing is copied over the default store.

## Interactive menu

Run `uv run studymate menu` to open the menu with your own tasks. To try it on the sample copy created above, use:

```sh
uv run studymate --data "$SM_DIR/records.json" menu
```

Choose **4 · Edit task**, enter the row number or the record ID, then choose **4 · Estimated hours** and enter a new value. For a numeric ID, enter it with the `id:` prefix, for example `id:12`. Press **Enter** at the value prompt to keep the current value. The menu shows the old and new values after an edit. Press **U** to undo it or **R** to redo it. Use **B** at a task or field selection to return to the main menu.

**5 · Delete task** shows the target and its ID. Enter **Y** to confirm. An empty answer, **N**, or an interruption at the confirmation keeps the record. Use **7 → 3** to export CSV and **8 → 1** to back up the active record file.

Each add, edit or deletion is one step. Importing several tasks or cleaning up several overdue tasks also counts as one step. Looking at tasks or reports preserves both histories. Making a fresh change after undo clears the redo history. **Q** or **0** ends the session. End of input or Ctrl+C also exits. Your tasks stay saved in the selected JSON file, and the next menu starts with empty undo and redo histories.

If another command changes the same records while the menu is open, the menu reloads the records when it detects the change, clears the old history and asks you to select the action again.

## Every command

Add an exam and capture its generated ID. The printed ID is the stable handle used by update/delete. `ADD_RESULT` contains `Added ID`, and the shell expression below keeps only the ID. Add a second item to show assignment-specific options.

```sh
ADD_RESULT=$(uv run studymate --data "$SM_DIR/records.json" add --kind exam --course py101 --title "Python final" --due 2026-12-21 --hours 6 --revision-days 7)
NEW_ID=${ADD_RESULT##* }
printf '%s\n' "$NEW_ID"
uv run studymate --data "$SM_DIR/records.json" add --kind assignment --course ma202 --title "Problem set" --due 2026-12-19 --hours 3 --lead-days 2 --completed-hours 0 --status pending
uv run studymate --data "$SM_DIR/records.json" list --kind exam --course PY101 --status pending
uv run studymate --data "$SM_DIR/records.json" search python --kind exam --course py101 --status pending
uv run studymate --data "$SM_DIR/records.json" update "$NEW_ID" --title "Revised final" --completed-hours 2 --status in_progress
uv run studymate --data "$SM_DIR/records.json" report agenda --as-of 2026-12-13 --days 7
uv run studymate --data "$SM_DIR/records.json" report workload
uv run studymate --data "$SM_DIR/records.json" export --output "$SM_DIR/exports/tasks.csv"
uv run studymate --data "$SM_DIR/records.json" backup
uv run studymate --data "$SM_DIR/records.json" delete "$NEW_ID"
uv run studymate --data "$SM_DIR/records.json" list
```

Expected: the exam's remaining hours become 4; export contains 32 records plus its header; backup prints a unique path under the temporary data folder's `backups/`. The final list runs in a separate process and contains 31 records with the deleted exam absent, proving persistence. Filter options combine with AND; search is a case-insensitive substring match in title or course; list/search sort by due date then ID.

Use the exported CSV to try an import into a separate store. The preview should report 32 importable records. The next command saves them. The last command previews overdue exams in that copy. Add `--yes` to make a backup and delete the listed items.

```sh
uv run studymate --data "$SM_DIR/imported.json" import --input "$SM_DIR/exports/tasks.csv" --dry-run
uv run studymate --data "$SM_DIR/imported.json" import --input "$SM_DIR/exports/tasks.csv"
uv run studymate --data "$SM_DIR/imported.json" purge-overdue --as-of 2026-12-13 --kind exam
```

The import summary counts rows read, imported, fixed, duplicated and rejected. Each rejected row includes a reason. `Fixed` counts newly imported rows whose kind, course, date, hours or status needed normalization after initial trimming. A title with only surrounding whitespace is trimmed and counts as zero fixes. Duplicate checks use kind, course, case-insensitive title and due date across the CSV and the destination store.

The following input is intentionally invalid: it returns **exit code 1**, prints a calendar-date error to stderr, and leaves the data unchanged. Do not use `set -e` for this intentionally failing command.

```sh
uv run studymate --data "$SM_DIR/records.json" add --kind exam --course PY101 --title "Invalid date" --due 2026-02-30 --hours 2
```

There are 11 top-level commands, including `menu`, `import` and `purge-overdue`, and three reports under `report`. All commands and nested reports support `--help`. Success returns 0, input or operation errors return 1, and argument-parsing errors return 2. Expected user errors have no traceback.

## Fields and rules

| Field | Rule |
| :---- | :---- |
| `id` | Automatically generated unique UUID string; stable on updates; readable fixed IDs in samples |
| `kind` | `exam` or `assignment`; immutable after creation |
| `course` | Trimmed and uppercased; `[A-Z]{2,8}[0-9]{2,4}` |
| `title` | Trimmed, 1–120 characters, including Unicode |
| `due_date` / CLI `--due` | Exact real `YYYY-MM-DD` calendar date; historical dates allowed |
| `estimated_hours` / `--hours` | Finite positive number |
| `completed_hours` / `--completed-hours` | Finite nonnegative number, default 0; may exceed estimate |
| `status` | `pending` (default), `in_progress`, `completed`; explicitly chosen, never inferred from hours |
| `revision_days` | Exams only; integer 1–365, default 7 |
| `lead_days` | Assignments only; integer 0–365, default 3 |

`update ID` accepts the optional add fields except kind, and requires at least one modification. An incompatible subtype option is an error even if it equals the other type's default. All changes are validated as a fresh item before saving; failed validation never saves partial changes.

`remaining_hours()` is zero for completed tasks and otherwise `max(estimated_hours - completed_hours, 0)`. Dates use the standard library calendar, years 0001–9999. Inputs whose action date or report window exceeds that calendar receive a clear error. Floating-point hours can show normal rounding effects; a workload total beyond the finite numeric range is rejected.

## Reports

In the menu, choose **6 → 1 Agenda** and press **Enter** to use `agenda_days`, or enter a different window from 1 to 365 days. The window starts today. For a reproducible CLI demo, use `report agenda --as-of 2026-12-13 --days 7`. For N days, the inclusive window is `[as_of, as_of + N - 1]`, N \= 1–365. Overdue means unfinished and `due_date < as_of`; today is not overdue. The first group includes unfinished items due in the window **or** whose polymorphic `action_date()` is at/before its last day. Already-started work with a distant deadline therefore appears too. Overdue items appear in the second group; completed items are excluded. Each group sorts by due date, ID and displays type, course, title, action date, deadline, remaining hours; empty groups say `None`.

**Workload** counts unfinished tasks and sums their remaining hours by course, sorting by descending hours and ascending course on ties. A zero-hour unfinished item still counts. Completed-only courses are omitted. A grand total is always printed, showing zero hours and zero unfinished tasks for empty data.

In **6 → 2 Workload**, press **Enter** to keep both preferences, **Y** to show both or **N** to hide both for this report. Use `--chart` for bars scaled to the busiest course. Use `--stats` for mean, median, maximum and population standard deviation of remaining hours **per unfinished task** in each course. Population SD measures the spread across all current unfinished tasks in that course. For remaining times of 2h and 6h, the mean is 4h and the population SD is 2h. A course with one unfinished task has a population SD of 0h.

In the menu, **6 → 3 What to start next** immediately shows up to `next_limit` unfinished tasks (five by default) using today as the reference date. Within each group, tasks are ordered by planned start date, deadline and ID. Overdue work appears last. Each current task shows when to start and an estimate of hours per day until its deadline.

```sh
uv run studymate --data "$SM_DIR/records.json" report workload --chart --stats
uv run studymate --data "$SM_DIR/records.json" report next --as-of 2026-12-13 --limit 3
```

## Storage and recovery

JSON is a top-level list of complete records. `load()` validates each record, rejects duplicate IDs and unknown kinds, and reports the failing record's position. Missing files are allowed; malformed JSON, invalid UTF-8, wrong structure/fields and invalid values stop the operation without rewriting the file. Fix the file or restore a known-good backup before retrying. `backup` also validates the store at startup; if damaged, first preserve the original manually rather than trying to operate through the application.

Writes go to a temporary file in the same folder, flush/fsync it, then replace the destination; failed replacement leaves the old bytes intact and cleans the temporary file. There is no concurrent-writer locking or full power-loss durability guarantee, so use one command at a time. CSV export writes UTF-8 with `csv.DictWriter` and correct newline handling, including quotes, commas, Unicode titles and empty-data headers. It includes both subtype columns plus `action_date` and `remaining_hours`. Export rejects the JSON path and filesystem aliases of it; other existing CSV destinations are replaced. Backup copies original bytes into an exclusively created UTC timestamp/UUID filename, so repeated backups do not overwrite each other. Runtime data, exports, backups, environments and caches are ignored by Git; `data/sample.json` is included.

## Schedule a daily backup on macOS

Run the following from the StudyMate project root to build an isolated demo copy in your home directory. Keep the copy at the same path while the cron rule is active.

```sh
(
  set -e
  SM_CRON_DIR=$(mktemp -d "$HOME/studymate-cron.XXXXXX")
  mkdir -p "$SM_CRON_DIR/src/studymate" "$SM_CRON_DIR/data/demo"
  cp pyproject.toml uv.lock README.md "$SM_CRON_DIR/"
  cp src/studymate/*.py "$SM_CRON_DIR/src/studymate/"
  cp data/sample.json "$SM_CRON_DIR/data/demo/records.json"
  cd "$SM_CRON_DIR"
  printf '%s\n' '{"data_path":"data/demo/records.json","agenda_days":14}' > config.json
  uv sync --locked
  pwd
)
```

Change to the absolute path printed by `pwd`. The menu and CLI now use `data/demo/records.json`. For the live demo, use `./.venv/bin/studymate menu` to add or edit a task, then verify it from a new process with `./.venv/bin/studymate search "your task title"`. Finish editing before taking the manual baseline and leave the records unchanged until after the comparison.

```sh
./.venv/bin/studymate list
MANUAL_BACKUP=$(./.venv/bin/studymate backup) && printf '%s\n' "$MANUAL_BACKUP"
touch backup.log
wc -l < backup.log
```

On the approved demo Mac, use `crontab -e` to add the following rule while keeping any other entries. Replace `/absolute/path/to/studymate` with the path printed above and keep the quotes. macOS cron runs the command at **18:00 local time** each day while the machine is awake. The log is written to the project root, and backups go under `backups/` next to the active data file, which is `data/demo/backups/` for this example.

```cron
0 18 * * * cd "/absolute/path/to/studymate" && ./.venv/bin/studymate backup >> backup.log 2>&1
```

1. To test a real trigger, temporarily use `* * * * *` in the same entry. Keep the Mac awake, wait for the next minute, and check `tail -n 5 backup.log`. Avoid running another manual backup during the check.
2. Restore `0 18 * * *` immediately after the first trigger, or after the check if the trigger fails. Verify with `crontab -l` that there is a single StudyMate rule and it uses the daily schedule.
3. Confirm the new log line names a different file from `$MANUAL_BACKUP`. From the demo root, run `cmp data/demo/records.json "path printed in the new log line"`. Exit status 0 confirms identical bytes. Record the actual trigger time and save the new log line and comparison result for the demo.

If the log stays empty, check the rule with `crontab -l`, confirm the Mac is awake, and check that cron can enter the demo directory and write the log. A failed `cd` happens before log redirection. If backup reports a missing file, inspect `config.json` and its data path from the demo root. To disable the schedule, remove the StudyMate entry with `crontab -e`.

## Architecture

```
README.md, .gitignore       project guide and Git exclusions
pyproject.toml, uv.lock     package definition and lockfile
config.json                 default settings
data/sample.json            synthetic tasks
tests/                      unittest suite
src/studymate/
  __init__.py  package initialization
  main.py        argparse, settings resolution, command dispatch and handled errors
  config.py      optional JSON settings and built-in defaults
  menu.py        interactive prompts, task selection and session undo/redo
  services.py    CRUD coordination, filtering/search and dict ID lookup
  validators.py  normalization, regex, date and finite-number validation
  models.py      StudyItem → Exam / Assignment; shared and overridden behavior
  reports.py     agenda, next-up ranking, workload charts and course statistics
  terminal.py    shared column widths, cell alignment and wrapping for printed tables
  storage.py     JSON loading, atomic saving, CSV import/export and backup
```

Both subclasses call `super()` and override `action_date()`; agenda calls that same method polymorphically. `StudyItem.from_dict()` restores the correct subclass, and `is_valid_status()` is a useful static validation method. No third-party runtime dependencies or unused features are included.

## Tests and verification

```sh
uv run python -m unittest discover -s tests -v
```

Tests use `unittest`, fixed dates, temporary files and separate Python processes. They never touch your runtime store or depend on the network/current date.

## Course requirements map

| Requirement | Actual location / behavior |
| :---- | :---- |
| User, problem, two record types, two useful reports | Pitch above; `Exam`/`Assignment`; `reports.agenda/workload` |
| CRUD, list/search and persistence | `services.StudyService.add/filter/update/delete`; `tests/test_cli.py` independent subprocesses |
| I · Functions, decomposition, type hints/docstrings | `main.main` delegates to menu, service, report and storage functions |
| II · Control flow and concrete exceptions | `main.main` dispatch and `(ValueError, OSError)` handling; `storage.load` record validation |
| III · Lists, dicts, set and nested structures | `StudyService._find` dict lookup; `storage.load` duplicate-ID set; `reports.agenda` dict of lists and `workload` dict of course dictionaries |
| IV · Comprehensions, lambda sorting, enumerate | `StudyService.filter/update`; `reports.workload` sorted lambda; `storage.load` enumerate for record error positions |
| V · JSON, missing/corrupt handling, CSV | `storage.load/save/export_csv`; `tests/test_storage.py` |
| VI · Regex and string normalization | `validators.validate_course/validate_date`; title `.strip()`, course `.upper()`, search `.casefold()` |
| VII · \>=5 argparse subcommands, pathlib, backup | `main.build_parser` defines 11 commands and three nested reports. `storage.backup` writes a timestamped copy. |
| VIII · Class initialization, methods, string display and serialization | `models.StudyItem.__init__/__str__/to_dict/from_dict`, inherited by both record types |
| IX · Base \+ two subclasses, super, overrides and polymorphism | `models.Exam/Assignment.__init__/action_date`; `reports.agenda`; `StudyItem.from_dict` classmethod and `is_valid_status` staticmethod |
| X · Layered architecture | `main`, `models`, `validators`, `storage`, `reports`, plus `services` |
| uv package, src layout, locked dependencies | `pyproject.toml`, `uv.lock`, `src/studymate`; no runtime dependencies |
| \>=30 synthetic samples and safe demo | `data/sample.json`, `tests/test_sample.py` |
| Robustness and extra-credit tests | `tests/test_validators.py`, `test_models.py`, `test_storage.py`, `test_reports.py`, `test_cli.py`, `test_sample.py`, `test_extras.py` |
| CSV import and cleaning report | `services.StudyService.import_csv`, `validators.clean_import_row`, `reports.render_import` |
| Interactive menu and session undo/redo | `studymate menu`, `tests/test_menu.py` |
| JSON settings | `config.py`, `config.json`, `tests/test_config.py` and `tests/test_cli.py` |
| Scheduled run | macOS cron invokes `studymate backup` at 18:00 using the rule above. |
| Course statistics and terminal chart | `reports.course_stats` uses `statistics.mean`, `median` and `pstdev`. `reports.render_workload` draws the chart. |
| Git and genuine member contributions | `.gitignore` excludes runtime and build files. Use the team repository history to verify individual contributions. |
| README and AI disclosure | Installation, command examples and AI use disclosure in this file |

## AI use disclosure

OpenAI Codex assisted with interpreting the assignment, optimizing code, tests, synthetic data and documentation, reviewing the submission files and running local checks.
