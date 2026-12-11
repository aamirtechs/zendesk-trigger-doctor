# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a worst-offenders table

Title: Show the rules with the most findings

Description: After the per-rule risk table, print a short
table of the five rules with the most findings (rule id,
rule name, findings), so a support lead can see at a
glance which rules need the most work. Findings are
counted per rule id, so the two R-101 rows in the sample
count together. Ties should break by rule id.

Difficulty: Easy

Acceptance criteria: the table appears in text output with
the correct top five for the sample file (R-112, R-117,
and R-126 with 2 findings each, then R-101 and R-102
with 1 each, in id order); JSON output is unchanged; a
test checks the table rows.

## 2. Add a rule type filter

Title: Let teams audit triggers and automations separately

Description: Add a --type flag (trigger or automation)
that audits only the rules of that type, so a team can
clean up triggers without wading through automations.
The summary counts, the per-rule risk table, and the
fire-count summary then cover only that type, duplicate
checks only compare rules inside the filter, and rows
with no type (malformed rows, rows with no name) are
dropped from the report while the filter is active.

Difficulty: Easy

Acceptance criteria: with --type trigger the sample
report covers 22 triggers with 1129 total fires, 21
findings, 16 errors, and 5 warnings, and the per-rule
risk table has only trigger rows; with --type automation
it covers 5 automations with 2925 total fires, 2
findings, and 2 errors; a test covers the filter; README
documents the flag.

## 3. Report the single idlest rule in the summary

Title: Print the rule idle the longest

Description: Add one line to the text summary naming the
rule idle the longest (rule id, rule name, last fired
date, days since last fired), so a support lead can act
on the worst case without reading every finding. Rules
that never fired do not count here, because they have no
last fired date. When nothing is idle, the line is
omitted.

Difficulty: Easy

Acceptance criteria: the line appears for the sample file
naming R-104, Old VIP escalation, last fired 2026-06-01,
185 days; it is absent for the clean file; JSON output is
unchanged; a test checks both cases.

## 4. Export the dead rule ids to a file

Title: Write the never-fired and idle rule ids to a file

Description: Add a --dead-out flag that writes the ids of
the never-fired and idle rules, one per line, to a file,
so the list can go straight into a Zendesk bulk delete or
a cleanup ticket. The text report is unchanged.

Difficulty: Easy

Acceptance criteria: with --dead-out dead.txt the file
contains R-104 and R-105 for the sample file, one id per
line in id order; the file is empty for the clean file; a
test checks the file contents.
