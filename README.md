# zendesk-trigger-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-trigger-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-trigger-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk
triggers and automations CSV export for the rule rot that
quietly breaks support routing: rules that never fired,
rules idle past 90 days, rules with no actions, rules
with impossible conditions (two values of the same field
under Meet ALL, which no ticket can ever satisfy), rules
referencing a deleted custom field or group, automations
with no self-invalidating condition that fire every hour
forever, triggers that auto-solve or auto-close tickets,
duplicate and near-duplicate rules (same conditions
ignoring case and order), rules with too many actions,
and rules with too few fires, plus bad data such as
malformed rows, invalid dates and fire counts, and
duplicate rule ids.

Trigger problems are one of the most common frustrations
for Zendesk administrators, with condition mismatches
the biggest offender: impossible logic that Zendesk never
warns about, deleted fields that silently stop a rule
matching, trigger order mistakes, and self-feeding loops
that send a requester the same email six times. Zendesk
says more than 80,000 companies use it, and BuiltWith
counts 284,793 live websites running Zendesk, so the
audience is large. Zendesk shows trigger and automation
lists inside its paid Admin Center with no audit view,
and config hygiene lives in paid tools such as Salto, so
no free offline CLI audits an exported rules file.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-trigger-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt
```

## Input format

A CSV export with a header row, one row per rule.
Columns used: `rule_id` (or `rule`, `id`), `rule_name`,
`rule_type`, `active`, `conditions`, `conditions_match`,
`actions`, `last_fired_at`, `fire_count`, `created_at`,
and `updated_at`. Extra columns are ignored, so a full
rules export works as-is. A UTF-8 BOM header is handled.
Only `rule_id` is required; the other columns are
optional, and the checks that need a missing column are
skipped.

`rule_name` also accepts `name` or `title`; `rule_type`
also accepts `type` or `kind`; `active` also accepts
`is_active` or `enabled`; `conditions` also accepts
`condition`; `conditions_match` also accepts `match`,
`qualifier`, or `match_type`; `actions` also accepts
`action`; `last_fired_at` also accepts `last_fired` or
`last_fired_date`; `fire_count` also accepts `fires` or
`times_fired`; `created_at` also accepts `created` or
`created_date`; `updated_at` also accepts `updated` or
`updated_date`.

The `active` flag accepts true, false, yes, no, 1, 0,
active, and inactive (case-insensitive). An empty flag
defaults to active. `rule_type` must be `trigger` or
`automation`.

Actions are semicolon-separated, in the usual Zendesk
shape:

```csv
rule_id,rule_name,rule_type,active,conditions,conditions_match,actions,last_fired_at,fire_count,created_at,updated_at
R-101,Notify requester on new ticket,trigger,true,status=new,all,notify requester: Thanks for contacting us; add tag: new,2026-12-01,120,2026-01-10,2026-11-20
R-108,Auto close solved tickets,automation,true,status=solved,all,set status: closed,2026-12-02,500,2026-01-20,2026-12-01
```

### Conditions format

The `conditions` column holds semicolon-separated
`field=value` pairs, for example:

```
status=new;group=Support;priority=high
```

The `conditions_match` column holds `all` (Meet all of
the following conditions, the default when the column is
missing or empty) or `any` (Meet any of the following
conditions). Under `all`, one field with two different
values is impossible, because no ticket can hold both
values at once. Under `any` the same pair is fine, since
only one of them needs to match. A repeated identical
condition, such as `status=open;status=open`, is a
redundant condition warning.

One optional reference file powers the checks that need
outside knowledge, and without it those checks are
skipped:

* `--deleted-file`: a text file with one deleted custom
  field or group name per line (blank lines and `#`
  comments skipped). Condition fields and group values
  naming them are errors, as are assign group actions
  naming them.

```
# Deleted custom fields and groups
legacy_region
old_priority
Legacy Support
```

Dates accept ISO 8601 with or without a timezone
(`2026-12-01`, `2026-12-01T09:30:00Z`), plus
day/month/year and month/day/year forms. A date with no
timezone is read as UTC. Fire counts accept whole numbers
with optional thousands commas.

## What it checks

Errors, the ones that mean a dead, duplicated, impossible,
looping, or badly recorded rule:

* `never-fired`: the rule never fired (fire count zero,
  or no fire count and no last fired date). Inactive rules
  skip this check, because they are switched off on
  purpose.
* `idle-rule`: the rule was last fired more than
  `--idle-days` (default 90) ago. Inactive rules skip this
  check.
* `no-actions`: the rule has no actions, so firing it does
  nothing.
* `impossible-conditions`: one field has two different
  values under Meet ALL, which no ticket can ever satisfy.
* `deleted-reference`: the rule references a custom field
  or group in the deleted file, which no longer exists.
* `runaway-automation`: the automation has no condition on
  time or state, so it fires on the same tickets every
  hour forever. The check is a field-name heuristic: an
  automation counts as self-invalidating when at least one
  condition field names time or state (hours since,
  minutes since, days since, created, updated, solved,
  status, or closed).
* `auto-solve-trigger`: the trigger solves or closes
  tickets with an action such as `set status: solved`, so
  tickets close without a human looking at them. This
  check applies to triggers only: an automation that
  closes solved tickets is normal Zendesk practice.
* `duplicate-rule`: the conditions match another rule
  exactly (same type, same match, same conditions
  ignoring case and order), so the two rules do the same
  thing.
* `duplicate-rule-id`: the same rule id twice in the
  export, so the rule was exported twice.
* `malformed-row`: a row with the wrong number of fields.
  The row is skipped and reported, never a crash.
* `empty-name`: a row with no rule name. The row is skipped
  and reported.
* `invalid-timestamp`: a last fired, created, or updated
  date that matches no known format. The row is still
  audited on the fields that did parse.
* `future-timestamp`: a last fired, created, or updated
  date after `--as-of` (default now).
* `invalid-fire-count`: a fire count that is not a valid
  non-negative whole number.
* `invalid-rule-type`: a rule type that is not trigger or
  automation. The type checks are skipped for that rule.
* `invalid-active-flag`: an active flag that is not true,
  false, yes, no, 1, 0, active, or inactive. The rule is
  treated as active.
* `invalid-conditions`: a conditions field with a part that
  has no `=` sign, or an empty field or value. The
  condition checks are skipped for that rule.
* `invalid-conditions-match`: a conditions match value
  that is not all or any. The rule is treated as all.

Warnings, patterns worth investigating:

* `low-fires`: the rule fired fewer than `--min-fires`
  (default 1) times. A zero fire count is covered by the
  never-fired check instead. Inactive rules skip this
  check.
* `too-many-actions`: the rule has more than
  `--max-actions` (default 5) actions, so it is hard to
  reason about.
* `no-conditions`: the trigger has no conditions, so it
  fires on every ticket event. Automations with no
  conditions get the runaway-automation error instead.
* `near-duplicate-rule`: the conditions match another rule
  exactly but the type or match differs, so the two rules
  overlap.
* `redundant-condition`: a condition repeats an earlier
  condition, so it adds nothing.
* `missing-last-fired`: the rule fired but has no last
  fired date.

The summary reports total rules, active and inactive
counts, trigger and automation counts, total fires, rules
fired, never fired, idle rules, duplicate and
near-duplicate rules, runaway automations, auto-solve
triggers, and impossible conditions, with a per-rule risk
table (score 10 per error, 3 per warning; HIGH 20+,
MEDIUM 6+) and a fire-count summary with total fires,
rules with fires, never fired, average fires per rule,
and the most fired rule.

## Usage

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt --as-of 2026-12-03
```

Captured output:

```
ERROR [duplicate-rule-id] R-101: rule id appears more than once in the export, so the rule was exported twice
ERROR [invalid-fire-count] R-116: fire_count 'many' is not a valid non-negative whole number
ERROR [invalid-timestamp] R-117: last_fired_at 'not-a-date' is not a readable date
ERROR [future-timestamp] R-118: last_fired_at 2026-12-10 00:00 is after the as-of date 2026-12-03 00:00
ERROR [malformed-row] row 20: row has 2 fields but the header has 11, so the row was skipped
ERROR [empty-name] R-120: row has no rule name, so the row was skipped
ERROR [invalid-rule-type] R-123: rule type 'workflow' is not trigger or automation, so the type checks were skipped
ERROR [invalid-active-flag] R-124: active flag 'maybe' is not true, false, yes, no, 1, 0, active, or inactive, so the rule was treated as active
ERROR [invalid-timestamp] R-130: updated_at '32/13/2026' is not a readable date
ERROR [duplicate-rule] R-102: conditions match rule R-101 exactly (same type, same match, same conditions ignoring case and order), so the two rules do the same thing
ERROR [impossible-conditions] R-103: field 'status' has two values under Meet ALL (open, solved), which no ticket can ever satisfy
ERROR [idle-rule] R-104: rule was last fired 2026-06-01, 185 days ago, past the 90-day limit
ERROR [never-fired] R-105: rule never fired
ERROR [no-actions] R-106: rule has no actions, so firing it does nothing
ERROR [auto-solve-trigger] R-107: trigger solves or closes tickets with action 'set status: solved', so tickets close without a human looking at them
ERROR [runaway-automation] R-109: automation has no condition on time or state, so it fires on the same tickets every hour forever
ERROR [deleted-reference] R-110: rule assigns to group 'Legacy Support', which no longer exists
ERROR [deleted-reference] R-111: condition references custom field 'legacy_region', which no longer exists
WARNING [too-many-actions] R-112: rule has 6 actions, more than the maximum of 5, so it is hard to reason about
WARNING [no-conditions] R-112: trigger has no conditions, so it fires on every ticket event
WARNING [near-duplicate-rule] R-114: conditions match rule R-103 exactly but the type or match differs, so the two rules overlap
WARNING [missing-last-fired] R-117: rule fired 7 times but has no last fired date
WARNING [redundant-condition] R-122: condition status=open repeats an earlier condition, so it adds nothing
WARNING [near-duplicate-rule] R-126: conditions match rule R-108 exactly but the type or match differs, so the two rules overlap
ERROR [auto-solve-trigger] R-126: trigger solves or closes tickets with action 'set status: solved', so tickets close without a human looking at them
WARNING [too-many-actions] R-127: rule has 6 actions, more than the maximum of 5, so it is hard to reason about
ERROR [duplicate-rule] R-128: conditions match rule R-101 exactly (same type, same match, same conditions ignoring case and order), so the two rules do the same thing
ERROR [runaway-automation] R-129: automation has no condition on time or state, so it fires on the same tickets every hour forever

Rules: 28, active: 27, inactive: 1, triggers: 22, automations: 5, findings: 28, errors: 21, warnings: 7
Total fires: 4074, rules fired: 26, never fired: 1, idle rules: 1, duplicate rules: 2, near-duplicate rules: 2, runaway automations: 2, auto-solve triggers: 2, impossible conditions: 1

Per-rule risk table:
rule     name                     type       errors warnings score risk
R-117    Bad last fired date      trigger         1        1    13 MEDIUM
R-126    Solved auto reply        trigger         1        1    13 MEDIUM
R-101    Second copy of R-101     trigger         1        0    10 MEDIUM
R-102    Notify requester on new  trigger         1        0    10 MEDIUM
R-103    Refund request routing   trigger         1        0    10 MEDIUM
R-104    Old VIP escalation       trigger         1        0    10 MEDIUM
R-105    Never used welcome       trigger         1        0    10 MEDIUM
R-106    Empty rule               trigger         1        0    10 MEDIUM
R-107    Auto solve on reply      trigger         1        0    10 MEDIUM
R-109    Hourly nudge forever     automation      1        0    10 MEDIUM
R-110    Escalate to legacy team  trigger         1        0    10 MEDIUM
R-111    Route by old field       trigger         1        0    10 MEDIUM
R-116    Bad fire count           trigger         1        0    10 MEDIUM
R-118    Future last fired        trigger         1        0    10 MEDIUM
R-123    Unknown type             workflow        1        0    10 MEDIUM
R-124    Bad active flag          trigger         1        0    10 MEDIUM
R-128    Case variant duplicate   trigger         1        0    10 MEDIUM
R-129    Automation with no condi automation      1        0    10 MEDIUM
R-130    Bad updated date         trigger         1        0    10 MEDIUM
R-112    Tag everything           trigger         0        2     6 MEDIUM
R-114    Refund routing automatio automation      0        1     3 LOW
R-122    Redundant condition      trigger         0        1     3 LOW
R-127    Six action rule          trigger         0        1     3 LOW
R-101    Notify requester on new  trigger         0        0     0 LOW
R-108    Auto close solved ticket automation      0        0     0 LOW
R-113    Low fire rule            trigger         0        0     0 LOW
R-121    Inactive old rule        trigger         0        0     0 LOW
R-125    Close solved after a wee automation      0        0     0 LOW

Fire-count summary:
Total fires: 4074, rules with fires: 26, never fired: 1, average fires per rule: 150.9
Most fired: R-109 (Hourly nudge forever) with 900 fires
```

The sample has 30 rows; the malformed row 20 and the
row with no name are skipped, so 28 rules are audited.
The headline numbers are 4074 total fires, 1 never-fired
rule (R-105), 1 idle rule (R-104, last fired 185 days
ago), 2 duplicate rules, 2 near-duplicate rules, 2
runaway automations, 2 auto-solve triggers, and 1
impossible condition. The worst cases are R-109, an
automation that nudges the Support group every hour with
no time or state condition and 900 fires, R-103, whose
Meet ALL conditions ask for a ticket that is both open
and solved, R-107 and R-126, which solve tickets without
a human looking at them, and R-110 and R-111, which
reference a deleted group and a deleted custom field.
R-121 is inactive and switched off, so its last fired
date in January does not count as idle, and R-128 only
differs from R-101 by case in the conditions
(`STATUS=New` against `status=new`), which is exactly
the near-duplicate the check is for. R-108 and R-125 are
healthy automations: their conditions name solved status
and hours since solved, so they stop firing once the
ticket moves on.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt --as-of 2026-12-03 --check
```

On `examples/clean.csv`, four clean rules, it exits 0:

```

Rules: 4, active: 4, inactive: 0, triggers: 3, automations: 1, findings: 0, errors: 0, warnings: 0
Total fires: 427, rules fired: 4, never fired: 0, idle rules: 0, duplicate rules: 0, near-duplicate rules: 0, runaway automations: 0, auto-solve triggers: 0, impossible conditions: 0

Per-rule risk table:
rule     name                     type       errors warnings score risk
C-201    Notify requester on new  trigger         0        0     0 LOW
C-202    Close solved tickets     automation      0        0     0 LOW
C-203    Escalate urgent tickets  trigger         0        0     0 LOW
C-204    Tag VIP requesters       trigger         0        0     0 LOW

Fire-count summary:
Total fires: 427, rules with fires: 4, never fired: 0, average fires per rule: 106.8
Most fired: C-202 (Close solved tickets) with 300 fires

All rules clean.
```

The clean file also passes at the default "now" (checked
2026-12-03); the `--as-of` date in the commands above
pins the run so the output stays reproducible.

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has one rule with no
conditions and too many actions, one with a redundant
condition, and one clean any-match rule, so it passes
`--check` (exit 0) and fails `--check --strict`
(exit 1), with 3 findings, 0 errors, and 3 warnings.
With a longer idle window the idle rule drops out of the
sample report:

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt --as-of 2026-12-03 --idle-days 200
```

That run leaves 27 findings, 20 errors, and 7 warnings,
with the `idle-rule` error for R-104 gone. With a higher
minimum fire count the low-fire warnings appear instead:

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt --as-of 2026-12-03 --min-fires 10
```

That run gives 31 findings, 21 errors, and 10 warnings,
with new `low-fires` warnings for R-113 (3 fires), R-117
(7 fires), and R-124 (8 fires). With a higher action cap
the too-many-actions warnings drop out:

```bash
python3 zendesk_trigger_doctor.py examples/sample.csv --deleted-file examples/deleted.txt --as-of 2026-12-03 --max-actions 6
```

That run leaves 26 findings, 21 errors, and 5 warnings,
with both `too-many-actions` warnings gone. Without the
deleted file the deleted reference checks are skipped,
leaving 26 findings, 19 errors, and 7 warnings.

`--json` emits the summary, the per-rule risk table, the
fire-count summary, and the findings as JSON, and `--out`
writes the report to a file.

## Options

| Flag | Meaning |
| --- | --- |
| `--deleted-file` | Text file with one deleted custom field or group name per line, used to flag rules referencing a deleted field or group |
| `--idle-days` | A rule last fired more than this many days ago is idle (default: 90) |
| `--min-fires` | A rule fired fewer times than this is low fires (default: 1) |
| `--max-actions` | A rule with more actions than this has too many actions (default: 5) |
| `--as-of` | Date to compare last fired dates against, for example 2026-12-03 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A row with no rule name is an empty-name error and is
  skipped.
* A bad date is an invalid-timestamp error, and the row is
  still audited on the fields that did parse, so one bad
  date never hides the other problems on the rule. A rule
  whose last fired date is unreadable also gets a
  missing-last-fired warning when its fire count is above
  zero, because the last firing cannot be established.
* A rule with no actions gets only the no-actions error,
  not a too-many-actions warning on top of it.
* A zero fire count is covered by the never-fired check,
  never by the low-fires warning.
* Inactive rules (active flag false) skip the never-fired,
  idle, and low-fires checks, because they are switched
  off on purpose, but every other check still applies to
  them.
* Condition comparison ignores case and order, so
  `status=new;group=Support` and `group=support;STATUS=New`
  match. An exact duplicate needs the same type, the same
  match, and the same conditions; the same conditions with
  a different type or match is a near-duplicate warning.
* Boundary rules are inclusive: a rule last fired exactly
  `--idle-days` ago passes, a fire count exactly at
  `--min-fires` passes, and an action count exactly at
  `--max-actions` passes.
* The runaway-automation check is a field-name heuristic,
  not a Zendesk simulation: a condition field naming time
  or state (hours since, minutes since, days since,
  created, updated, solved, status, or closed) counts as
  self-invalidating. A field named differently that still
  invalidates itself, such as a custom "escalated" flag,
  is not recognized.
* The auto-solve check applies to triggers only, and
  covers `set status: solved`, `set status: closed`,
  `set status to solved`, `solve ticket`, and
  `close ticket`.
* A rule with no fire count and no last fired date counts
  as never fired. A rule with a fire count above zero and
  no last fired date gets a missing-last-fired warning
  instead.
* Findings are attributed to rules by source line in the
  per-rule risk table, so two rows sharing one rule id are
  scored separately.
* A blank line in the file is skipped silently. A rule
  name longer than 24 characters is truncated in the risk
  table.
* `--as-of` makes runs reproducible: without it, the idle
  and future-timestamp checks compare against the current
  time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

108 tests, all passing: timestamp, fire count, active
flag, and condition parsing, header aliases and BOM
handling, duplicate rule ids, malformed rows, empty names,
invalid and future timestamps, invalid fire counts,
invalid rule types, active flags, conditions, and match
values, duplicate and near-duplicate rules including case
and order variants, impossible conditions under all versus
any, redundant conditions, no actions and the action count
boundary, no conditions, runaway automations and the
self-invalidating heuristic, auto-solve triggers, never
fired, idle and low-fires boundaries, missing last fired
dates, inactive exemptions, deleted field and group
references, summary counts and the per-rule risk table
including attribution by source line, fire-count summary,
text and JSON output, and `--check` and `--strict` exit
codes, plus end-to-end runs of all three example files.
The same 108 tests pass under pytest.

## License

MIT. See [LICENSE](LICENSE).
