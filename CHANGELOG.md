# Changelog

## 1.0.0 - 2026-12-03

Initial release.

* Zendesk triggers and automations audit over a rules CSV
  export: rules that never fired, rules idle past 90 days,
  rules with no actions, rules with impossible conditions
  (two values of the same field under Meet ALL), rules
  referencing a deleted custom field or group, automations
  with no self-invalidating condition that fire every hour
  forever, triggers that auto-solve or auto-close tickets,
  duplicate and near-duplicate rules (same conditions
  ignoring case and order), rules with too many actions,
  and rules with too few fires.
* Conditions format: semicolon-separated field=value pairs
  in the conditions column, for example
  "status=new;group=Support;priority=high", with a
  conditions_match column holding "all" (Meet all, the
  default) or "any" (Meet any). Under "all", one field with
  two different values is impossible, because no ticket can
  hold both values at once; under "any" the same pair is
  fine. A repeated identical condition is a redundant
  condition warning.
* Reference file for the checks that need outside
  knowledge: --deleted-file (one deleted custom field or
  group name per line) for deleted references. Without it
  those checks are skipped.
* Runaway-automation check is a field-name heuristic:
  an automation counts as self-invalidating when at least
  one condition field names time or state (hours since,
  minutes since, days since, created, updated, solved,
  status, or closed). An automation with no such condition
  fires on the same tickets every hour forever.
* Auto-solve check applies to triggers only: an automation
  that closes solved tickets is normal Zendesk practice,
  while a trigger that solves or closes tickets does it
  without a human looking at them.
* Near-duplicate means the same normalized condition set
  with a different rule type or a different match
  qualifier; an exact duplicate needs the same type, the
  same match, and the same conditions.
* Data quality checks: duplicate rule ids, malformed rows,
  empty rule names, invalid or future timestamps, invalid
  fire counts, invalid rule types, invalid active flags,
  invalid conditions, and invalid conditions match values.
* Inactive rules (active flag false) skip the never-fired,
  idle, and low-fires checks, because they are switched
  off on purpose; a zero fire count is covered by the
  never-fired check, never by the low-fires warning.
* Per-rule risk table (score 10 per error, 3 per warning;
  HIGH 20+, MEDIUM 6+) and a fire-count summary with total
  fires, rules fired, never fired, average fires, and the
  most fired rule. Findings are attributed to rules by
  source line, so two rows sharing one rule id are scored
  separately.
* Defensive timestamp parsing (ISO 8601 with or without
  a timezone, plus common day/month/year forms); a bad row
  is reported as a finding and never crashes the run.
  UTF-8 BOM headers and extra columns handled.
* Findings carry a rule id, a check name, a severity
  (error or warning), and a message; errors and warnings
  are counted in the summary.
* Text and --json output, --out file output, --deleted-file,
  --idle-days, --min-fires, --max-actions, and --as-of
  thresholds, and a --check CI gate that exits 1 on errors
  (and on warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
