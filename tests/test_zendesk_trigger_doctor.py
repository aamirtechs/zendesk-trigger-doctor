"""Tests for zendesk-trigger-doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zendesk_trigger_doctor as ztd

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples")

AS_OF = datetime(2026, 12, 3, tzinfo=timezone.utc)

HEADER = ("rule_id,rule_name,rule_type,active,conditions,"
          "conditions_match,actions,last_fired_at,fire_count,"
          "created_at,updated_at\n")

DELETED = ("# deleted fields and groups\n"
           "legacy_region\n"
           "old_priority\n"
           "Legacy Support\n")

RECENT = datetime(2026, 12, 1, tzinfo=timezone.utc)


def write_file(content, suffix=".csv"):
    """Write content to a temp file and return its path."""
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=suffix, delete=False, encoding="utf-8")
    handle.write(content)
    handle.close()
    return handle.name


def make_rule(rule_id="R-1", name="Test rule", rule_type="trigger",
              active=True, conditions=None, match="all",
              actions=None, last_fired_at=RECENT, fire_count=10,
              line=2):
    """Build one rule dict for audit() tests."""
    return {"id": rule_id, "name": name, "type": rule_type,
            "active": active, "conditions": conditions or [],
            "conditions_broken": False, "match": match,
            "actions": actions if actions is not None
            else ["add tag: test"],
            "last_fired_at": last_fired_at,
            "fire_count": fire_count, "created_at": None,
            "updated_at": None, "line": line}


def run_cli(args):
    """Run main() with args, capturing output, return code/out/err."""
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = ztd.main(args)
    return code, out.getvalue(), err.getvalue()


def parse(content, as_of=AS_OF):
    """Parse CSV content, return (rules, findings)."""
    path = write_file(content)
    try:
        return ztd.parse_csv(path, as_of)
    finally:
        os.unlink(path)


def audit_rules(rules, **kwargs):
    """Audit rule dicts, return findings."""
    return ztd.audit(rules, AS_OF, **kwargs)


def checks(findings):
    """Return the set of check names in findings."""
    return {item.rule_name for item in findings}


def by_rule(findings, rule_id):
    """Return findings for one rule id."""
    return [item for item in findings if item.rule == rule_id]


class TestParseTimestamp(unittest.TestCase):
    def test_iso_date(self):
        parsed = ztd.parse_timestamp("2026-11-20")
        self.assertEqual(parsed, datetime(2026, 11, 20,
                                          tzinfo=timezone.utc))

    def test_iso_datetime_with_z(self):
        parsed = ztd.parse_timestamp("2026-11-20T09:30:00Z")
        self.assertEqual(parsed, datetime(2026, 11, 20, 9, 30,
                                          tzinfo=timezone.utc))

    def test_iso_datetime_with_offset(self):
        parsed = ztd.parse_timestamp("2026-11-20T09:30:00+02:00")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.utcoffset().total_seconds(), 7200)

    def test_day_month_year(self):
        parsed = ztd.parse_timestamp("20/11/2026")
        self.assertEqual(parsed, datetime(2026, 11, 20,
                                          tzinfo=timezone.utc))

    def test_empty_returns_none(self):
        self.assertIsNone(ztd.parse_timestamp(""))
        self.assertIsNone(ztd.parse_timestamp(None))

    def test_invalid_returns_none(self):
        self.assertIsNone(ztd.parse_timestamp("not-a-date"))
        self.assertIsNone(ztd.parse_timestamp("32/13/2026"))


class TestParseFireCount(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(ztd.parse_fire_count("42"), (42, True))

    def test_commas(self):
        self.assertEqual(ztd.parse_fire_count("1,200"), (1200, True))

    def test_empty(self):
        self.assertEqual(ztd.parse_fire_count(""), (None, True))

    def test_zero(self):
        self.assertEqual(ztd.parse_fire_count("0"), (0, True))

    def test_negative_invalid(self):
        self.assertEqual(ztd.parse_fire_count("-3"), (None, False))

    def test_text_invalid(self):
        self.assertEqual(ztd.parse_fire_count("many"), (None, False))


class TestParseActive(unittest.TestCase):
    def test_true_values(self):
        for text in ("true", "True", "TRUE", "yes", "1", "active"):
            self.assertEqual(ztd.parse_active(text), (True, True))

    def test_false_values(self):
        for text in ("false", "False", "no", "0", "inactive"):
            self.assertEqual(ztd.parse_active(text), (False, True))

    def test_empty_defaults_active(self):
        self.assertEqual(ztd.parse_active(""), (True, True))
        self.assertEqual(ztd.parse_active(None), (True, True))

    def test_invalid(self):
        self.assertEqual(ztd.parse_active("maybe"), (True, False))


class TestParseConditions(unittest.TestCase):
    def test_single(self):
        conditions, error = ztd.parse_conditions("status=new")
        self.assertIsNone(error)
        self.assertEqual(conditions, [("status", "new")])

    def test_multiple(self):
        conditions, error = ztd.parse_conditions(
            "status=new;group=Support;priority=high")
        self.assertIsNone(error)
        self.assertEqual(conditions, [("status", "new"),
                                      ("group", "Support"),
                                      ("priority", "high")])

    def test_empty(self):
        conditions, error = ztd.parse_conditions("")
        self.assertIsNone(error)
        self.assertEqual(conditions, [])

    def test_field_lowercased(self):
        conditions, _error = ztd.parse_conditions("STATUS=New")
        self.assertEqual(conditions, [("status", "New")])

    def test_missing_equals(self):
        _conditions, error = ztd.parse_conditions("status")
        self.assertIsNotNone(error)
        self.assertIn("no '=' sign", error)

    def test_empty_field(self):
        _conditions, error = ztd.parse_conditions("=new")
        self.assertIsNotNone(error)

    def test_empty_value(self):
        _conditions, error = ztd.parse_conditions("status=")
        self.assertIsNotNone(error)

    def test_normalize_condition_set(self):
        first = ztd.normalize_condition_set(
            [("status", "New"), ("group", "Support")])
        second = ztd.normalize_condition_set(
            [("group", "support"), ("status", "new")])
        self.assertEqual(first, second)


class TestActionHelpers(unittest.TestCase):
    def test_assign_group(self):
        self.assertTrue(ztd.is_assign_group(
            "assign group: Support"))
        self.assertTrue(ztd.is_assign_group(
            "assign to group: Billing"))
        self.assertFalse(ztd.is_assign_group("add tag: x"))

    def test_auto_solve(self):
        self.assertTrue(ztd.is_auto_solve("set status: solved"))
        self.assertTrue(ztd.is_auto_solve("set status: closed"))
        self.assertTrue(ztd.is_auto_solve("set status to solved"))
        self.assertTrue(ztd.is_auto_solve("solve ticket"))
        self.assertTrue(ztd.is_auto_solve("close ticket"))
        self.assertFalse(ztd.is_auto_solve("set status: open"))
        self.assertFalse(ztd.is_auto_solve("set status: pending"))
        self.assertFalse(ztd.is_auto_solve("add tag: solved"))


class TestParseCsv(unittest.TestCase):
    def test_clean_row(self):
        content = HEADER + ("R-1,Test rule,trigger,true,status=new,"
                            "all,add tag: x,2026-12-01,10,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(findings, [])
        self.assertEqual(len(rules), 1)
        rule = rules[0]
        self.assertEqual(rule["id"], "R-1")
        self.assertEqual(rule["name"], "Test rule")
        self.assertEqual(rule["type"], "trigger")
        self.assertTrue(rule["active"])
        self.assertEqual(rule["conditions"], [("status", "new")])
        self.assertEqual(rule["match"], "all")
        self.assertEqual(rule["fire_count"], 10)

    def test_header_aliases(self):
        content = ("id,name,type,is_active,condition,match,action,"
                   "last_fired,fires,created,updated\n"
                   "R-1,Alias rule,automation,yes,status=solved,"
                   "any,set status: closed,2026-12-01,5,"
                   "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(findings, [])
        self.assertEqual(rules[0]["type"], "automation")
        self.assertEqual(rules[0]["match"], "any")
        self.assertEqual(rules[0]["fire_count"], 5)

    def test_bom_header(self):
        content = "\ufeff" + HEADER + (
            "R-1,Test rule,trigger,true,status=new,all,"
            "add tag: x,2026-12-01,10,2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(findings, [])
        self.assertEqual(len(rules), 1)

    def test_missing_rule_id_column(self):
        content = "rule_name,rule_type\nTest rule,trigger\n"
        path = write_file(content)
        try:
            with self.assertRaises(ValueError) as caught:
                ztd.parse_csv(path, AS_OF)
            self.assertIn("no rule_id column", str(caught.exception))
        finally:
            os.unlink(path)

    def test_empty_file(self):
        path = write_file("")
        try:
            with self.assertRaises(ValueError) as caught:
                ztd.parse_csv(path, AS_OF)
            self.assertIn("empty", str(caught.exception))
        finally:
            os.unlink(path)

    def test_malformed_row_skipped(self):
        content = HEADER + "R-1,Broken row\n"
        rules, findings = parse(content)
        self.assertEqual(rules, [])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_name, "malformed-row")

    def test_empty_name_skipped(self):
        content = HEADER + ("R-1,,trigger,true,status=new,all,"
                            "add tag: x,2026-12-01,10,2026-01-01,"
                            "2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(rules, [])
        self.assertEqual(findings[0].rule_name, "empty-name")

    def test_duplicate_rule_id(self):
        content = HEADER + (
            "R-1,First,trigger,true,status=new,all,add tag: a,"
            "2026-12-01,10,2026-01-01,2026-11-01\n"
            "R-1,Second,trigger,true,status=open,all,add tag: b,"
            "2026-12-01,5,2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(len(rules), 2)
        self.assertIn("duplicate-rule-id", checks(findings))

    def test_invalid_timestamps(self):
        content = HEADER + ("R-1,Bad dates,trigger,true,status=new,"
                            "all,add tag: x,not-a-date,10,"
                            "2026-01-01,32/13/2026\n")
        rules, findings = parse(content)
        self.assertEqual(len(rules), 1)
        self.assertEqual(
            len(by_rule(findings, "R-1")), 2)
        self.assertTrue(all(
            item.rule_name == "invalid-timestamp"
            for item in findings))

    def test_future_timestamp(self):
        content = HEADER + ("R-1,Future,trigger,true,status=new,"
                            "all,add tag: x,2026-12-10,10,"
                            "2026-01-01,2026-11-01\n")
        _rules, findings = parse(content)
        self.assertIn("future-timestamp", checks(findings))

    def test_invalid_fire_count(self):
        content = HEADER + ("R-1,Bad count,trigger,true,status=new,"
                            "all,add tag: x,2026-12-01,many,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(len(rules), 1)
        self.assertIsNone(rules[0]["fire_count"])
        self.assertIn("invalid-fire-count", checks(findings))

    def test_invalid_rule_type(self):
        content = HEADER + ("R-1,Weird,workflow,true,status=new,"
                            "all,add tag: x,2026-12-01,10,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["type"], "workflow")
        self.assertIn("invalid-rule-type", checks(findings))

    def test_invalid_active_flag(self):
        content = HEADER + ("R-1,Maybe,trigger,maybe,status=new,"
                            "all,add tag: x,2026-12-01,10,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertTrue(rules[0]["active"])
        self.assertIn("invalid-active-flag", checks(findings))

    def test_invalid_conditions(self):
        content = HEADER + ("R-1,Broken conditions,trigger,true,"
                            "status,all,add tag: x,2026-12-01,10,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertTrue(rules[0]["conditions_broken"])
        self.assertIn("invalid-conditions", checks(findings))

    def test_invalid_conditions_match(self):
        content = HEADER + ("R-1,Bad match,trigger,true,status=new,"
                            "some,add tag: x,2026-12-01,10,"
                            "2026-01-01,2026-11-01\n")
        rules, findings = parse(content)
        self.assertEqual(rules[0]["match"], "all")
        self.assertIn("invalid-conditions-match", checks(findings))

    def test_blank_lines_skipped(self):
        content = HEADER + "\n" + (
            "R-1,Test rule,trigger,true,status=new,all,add tag: x,"
            "2026-12-01,10,2026-01-01,2026-11-01\n\n")
        rules, findings = parse(content)
        self.assertEqual(len(rules), 1)
        self.assertEqual(findings, [])


class TestDuplicates(unittest.TestCase):
    def test_exact_duplicate(self):
        first = make_rule("R-1", conditions=[("status", "new")])
        second = make_rule("R-2", conditions=[("status", "new")],
                           line=3)
        findings = audit_rules([first, second])
        self.assertIn("duplicate-rule", checks(by_rule(findings, "R-2")))
        self.assertEqual(by_rule(findings, "R-1"), [])

    def test_duplicate_ignores_case_and_order(self):
        first = make_rule("R-1", conditions=[
            ("status", "new"), ("group", "Support")])
        second = make_rule("R-2", conditions=[
            ("group", "support"), ("STATUS", "New")], line=3)
        findings = audit_rules([first, second])
        self.assertIn("duplicate-rule", checks(by_rule(findings, "R-2")))

    def test_near_duplicate_different_type(self):
        first = make_rule("R-1", conditions=[("status", "new")])
        second = make_rule("R-2", rule_type="automation",
                           conditions=[("status", "new")], line=3)
        findings = audit_rules([first, second])
        second_checks = checks(by_rule(findings, "R-2"))
        self.assertIn("near-duplicate-rule", second_checks)
        self.assertNotIn("duplicate-rule", second_checks)

    def test_near_duplicate_different_match(self):
        first = make_rule("R-1", conditions=[("status", "new")])
        second = make_rule("R-2", match="any",
                           conditions=[("status", "new")], line=3)
        findings = audit_rules([first, second])
        self.assertIn("near-duplicate-rule",
                      checks(by_rule(findings, "R-2")))

    def test_different_conditions_not_duplicate(self):
        first = make_rule("R-1", conditions=[("status", "new")])
        second = make_rule("R-2", conditions=[("status", "open")],
                           line=3)
        findings = audit_rules([first, second])
        self.assertEqual(findings, [])

    def test_empty_conditions_not_duplicate(self):
        first = make_rule("R-1", conditions=[])
        second = make_rule("R-2", conditions=[], line=3)
        findings = audit_rules([first, second])
        self.assertNotIn("duplicate-rule", checks(findings))
        self.assertNotIn("near-duplicate-rule", checks(findings))


class TestImpossibleConditions(unittest.TestCase):
    def test_two_values_under_all(self):
        rule = make_rule(conditions=[("status", "open"),
                                     ("status", "solved")])
        findings = audit_rules([rule])
        self.assertIn("impossible-conditions", checks(findings))

    def test_two_values_under_any_is_fine(self):
        rule = make_rule(match="any", conditions=[
            ("status", "open"), ("status", "solved")])
        findings = audit_rules([rule])
        self.assertNotIn("impossible-conditions", checks(findings))

    def test_same_value_twice_is_redundant(self):
        rule = make_rule(conditions=[("status", "open"),
                                     ("status", "open")])
        findings = audit_rules([rule])
        found = checks(findings)
        self.assertIn("redundant-condition", found)
        self.assertNotIn("impossible-conditions", found)

    def test_values_differ_only_by_case(self):
        rule = make_rule(conditions=[("status", "Open"),
                                     ("status", "open")])
        findings = audit_rules([rule])
        found = checks(findings)
        self.assertIn("redundant-condition", found)
        self.assertNotIn("impossible-conditions", found)

    def test_broken_conditions_skip_impossible(self):
        rule = make_rule(conditions=[])
        rule["conditions_broken"] = True
        findings = audit_rules([rule])
        self.assertNotIn("impossible-conditions", checks(findings))


class TestActions(unittest.TestCase):
    def test_no_actions(self):
        rule = make_rule(actions=[])
        findings = audit_rules([rule])
        self.assertIn("no-actions", checks(findings))

    def test_no_actions_only(self):
        rule = make_rule(conditions=[("status", "new")], actions=[])
        findings = audit_rules([rule])
        self.assertEqual(len(by_rule(findings, "R-1")), 1)

    def test_too_many_actions_boundary(self):
        five = ["add tag: %d" % number for number in range(5)]
        rule = make_rule(actions=five)
        self.assertNotIn("too-many-actions",
                         checks(audit_rules([rule])))
        six = ["add tag: %d" % number for number in range(6)]
        rule = make_rule(actions=six)
        self.assertIn("too-many-actions",
                      checks(audit_rules([rule])))

    def test_max_actions_flag(self):
        six = ["add tag: %d" % number for number in range(6)]
        rule = make_rule(actions=six)
        self.assertNotIn("too-many-actions",
                         checks(audit_rules([rule], max_actions=6)))


class TestConditionsPresence(unittest.TestCase):
    def test_trigger_no_conditions_warns(self):
        rule = make_rule(conditions=[])
        findings = audit_rules([rule])
        self.assertIn("no-conditions", checks(findings))

    def test_automation_no_conditions_is_runaway_not_warning(self):
        rule = make_rule(rule_type="automation", conditions=[])
        findings = audit_rules([rule])
        found = checks(findings)
        self.assertIn("runaway-automation", found)
        self.assertNotIn("no-conditions", found)


class TestRunawayAutomation(unittest.TestCase):
    def test_group_only_is_runaway(self):
        rule = make_rule(rule_type="automation",
                         conditions=[("group", "Support")])
        findings = audit_rules([rule])
        self.assertIn("runaway-automation", checks(findings))

    def test_status_condition_is_safe(self):
        rule = make_rule(rule_type="automation",
                         conditions=[("status", "solved")])
        findings = audit_rules([rule])
        self.assertNotIn("runaway-automation", checks(findings))

    def test_hours_since_condition_is_safe(self):
        rule = make_rule(rule_type="automation", conditions=[
            ("status", "solved"), ("hours since solved", "96")])
        findings = audit_rules([rule])
        self.assertNotIn("runaway-automation", checks(findings))

    def test_created_condition_is_safe(self):
        rule = make_rule(rule_type="automation",
                         conditions=[("hours since created", "72")])
        findings = audit_rules([rule])
        self.assertNotIn("runaway-automation", checks(findings))

    def test_trigger_with_group_only_is_not_runaway(self):
        rule = make_rule(conditions=[("group", "Support")])
        findings = audit_rules([rule])
        self.assertNotIn("runaway-automation", checks(findings))


class TestAutoSolve(unittest.TestCase):
    def test_trigger_set_solved(self):
        rule = make_rule(actions=["set status: solved"])
        findings = audit_rules([rule])
        self.assertIn("auto-solve-trigger", checks(findings))

    def test_trigger_set_closed(self):
        rule = make_rule(actions=["set status: closed"])
        findings = audit_rules([rule])
        self.assertIn("auto-solve-trigger", checks(findings))

    def test_trigger_set_open_is_fine(self):
        rule = make_rule(actions=["set status: open"])
        findings = audit_rules([rule])
        self.assertNotIn("auto-solve-trigger", checks(findings))

    def test_automation_set_solved_is_not_flagged(self):
        rule = make_rule(rule_type="automation",
                         conditions=[("status", "solved")],
                         actions=["set status: closed"])
        findings = audit_rules([rule])
        self.assertNotIn("auto-solve-trigger", checks(findings))

    def test_one_finding_per_rule(self):
        rule = make_rule(actions=["set status: solved",
                                  "set status: closed"])
        findings = audit_rules([rule])
        self.assertEqual(
            len([item for item in findings
                 if item.rule_name == "auto-solve-trigger"]), 1)


class TestFiring(unittest.TestCase):
    def test_never_fired_zero_count(self):
        rule = make_rule(fire_count=0, last_fired_at=None)
        findings = audit_rules([rule])
        self.assertIn("never-fired", checks(findings))

    def test_never_fired_no_count_no_date(self):
        rule = make_rule(fire_count=None, last_fired_at=None)
        findings = audit_rules([rule])
        self.assertIn("never-fired", checks(findings))

    def test_idle_boundary(self):
        exactly = datetime(2026, 9, 4, tzinfo=timezone.utc)
        rule = make_rule(last_fired_at=exactly)
        self.assertNotIn("idle-rule",
                         checks(audit_rules([rule], idle_days=90)))
        one_over = datetime(2026, 9, 3, tzinfo=timezone.utc)
        rule = make_rule(last_fired_at=one_over)
        self.assertIn("idle-rule",
                      checks(audit_rules([rule], idle_days=90)))

    def test_idle_message_days(self):
        old = datetime(2026, 6, 1, tzinfo=timezone.utc)
        rule = make_rule(last_fired_at=old)
        findings = audit_rules([rule], idle_days=90)
        idle = [item for item in findings
                if item.rule_name == "idle-rule"][0]
        self.assertIn("185 days ago", idle.message)

    def test_idle_days_flag(self):
        old = datetime(2026, 6, 1, tzinfo=timezone.utc)
        rule = make_rule(last_fired_at=old)
        self.assertNotIn("idle-rule",
                         checks(audit_rules([rule], idle_days=200)))

    def test_low_fires_boundary(self):
        rule = make_rule(fire_count=1)
        self.assertNotIn("low-fires",
                         checks(audit_rules([rule], min_fires=1)))
        rule = make_rule(fire_count=9)
        self.assertIn("low-fires",
                      checks(audit_rules([rule], min_fires=10)))
        rule = make_rule(fire_count=10)
        self.assertNotIn("low-fires",
                         checks(audit_rules([rule], min_fires=10)))

    def test_zero_count_is_never_fired_not_low(self):
        rule = make_rule(fire_count=0, last_fired_at=None)
        findings = audit_rules([rule], min_fires=10)
        found = checks(findings)
        self.assertIn("never-fired", found)
        self.assertNotIn("low-fires", found)

    def test_missing_last_fired(self):
        rule = make_rule(fire_count=7, last_fired_at=None)
        findings = audit_rules([rule])
        self.assertIn("missing-last-fired", checks(findings))

    def test_inactive_skips_firing_checks(self):
        rule = make_rule(active=False, fire_count=0,
                         last_fired_at=None)
        findings = audit_rules([rule], min_fires=10)
        found = checks(findings)
        self.assertNotIn("never-fired", found)
        self.assertNotIn("low-fires", found)
        rule = make_rule(active=False,
                         last_fired_at=datetime(2026, 1, 5,
                                                tzinfo=timezone.utc))
        findings = audit_rules([rule])
        self.assertNotIn("idle-rule", checks(findings))

    def test_inactive_still_gets_missing_last_fired(self):
        rule = make_rule(active=False, fire_count=7,
                         last_fired_at=None)
        findings = audit_rules([rule])
        self.assertIn("missing-last-fired", checks(findings))


class TestDeletedReferences(unittest.TestCase):
    def setUp(self):
        self.deleted = ztd.load_names(write_file(DELETED))

    def test_deleted_field(self):
        rule = make_rule(conditions=[("legacy_region", "EMEA")])
        findings = audit_rules([rule], deleted_names=self.deleted)
        self.assertIn("deleted-reference", checks(findings))

    def test_deleted_group_condition_value(self):
        rule = make_rule(conditions=[("group", "Legacy Support")])
        findings = audit_rules([rule], deleted_names=self.deleted)
        self.assertIn("deleted-reference", checks(findings))

    def test_deleted_group_action(self):
        rule = make_rule(actions=["assign group: Legacy Support"])
        findings = audit_rules([rule], deleted_names=self.deleted)
        self.assertIn("deleted-reference", checks(findings))

    def test_live_field_and_group_pass(self):
        rule = make_rule(conditions=[("group", "Support")],
                         actions=["assign group: Billing"])
        findings = audit_rules([rule], deleted_names=self.deleted)
        self.assertNotIn("deleted-reference", checks(findings))

    def test_without_file_checks_skipped(self):
        rule = make_rule(conditions=[("legacy_region", "EMEA")],
                         actions=["assign group: Legacy Support"])
        findings = audit_rules([rule], deleted_names=None)
        self.assertNotIn("deleted-reference", checks(findings))

    def test_load_names_skips_comments_and_blanks(self):
        names = ztd.load_names(write_file(
            "# comment\n\nLegacy Support\n\n"))
        self.assertEqual(names, {"legacy support"})

    def test_load_names_missing_file(self):
        with self.assertRaises(ValueError):
            ztd.load_names("/tmp/does-not-exist-ztd.txt")


class TestSummarize(unittest.TestCase):
    def test_summary_counts(self):
        rules = [
            make_rule("R-1", conditions=[("status", "new")],
                      fire_count=100),
            make_rule("R-2", rule_type="automation",
                      conditions=[("status", "solved")],
                      fire_count=50, line=3),
            make_rule("R-3", active=False, fire_count=0,
                      last_fired_at=None, line=4),
        ]
        findings = audit_rules(rules)
        summary = ztd.summarize(rules, findings, AS_OF)
        self.assertEqual(summary["rules"], 3)
        self.assertEqual(summary["active"], 2)
        self.assertEqual(summary["inactive"], 1)
        self.assertEqual(summary["triggers"], 2)
        self.assertEqual(summary["automations"], 1)
        self.assertEqual(summary["total_fires"], 150)
        self.assertEqual(summary["fired"], 2)
        self.assertEqual(summary["never_fired"], 1)
        self.assertEqual(summary["average_fires"], 50.0)
        self.assertEqual(summary["most_fired"]["rule"], "R-1")

    def test_risk_levels(self):
        self.assertEqual(ztd.risk_level(0), "LOW")
        self.assertEqual(ztd.risk_level(3), "LOW")
        self.assertEqual(ztd.risk_level(6), "MEDIUM")
        self.assertEqual(ztd.risk_level(19), "MEDIUM")
        self.assertEqual(ztd.risk_level(20), "HIGH")

    def test_per_rule_table_sorted_by_score(self):
        bad = make_rule("R-1", conditions=[("status", "new")],
                        actions=[])
        good = make_rule("R-2", conditions=[("status", "open")],
                         line=3)
        findings = audit_rules([bad, good])
        summary = ztd.summarize([bad, good], findings, AS_OF)
        self.assertEqual(summary["per_rule"][0]["rule"], "R-1")
        self.assertEqual(summary["per_rule"][0]["score"], 10)
        self.assertEqual(summary["per_rule"][0]["risk"], "MEDIUM")
        self.assertEqual(summary["per_rule"][1]["score"], 0)

    def test_per_rule_attributes_by_line_not_id(self):
        content = HEADER + (
            "R-1,First,trigger,true,status=new,all,add tag: a,"
            "2026-12-01,10,2026-01-01,2026-11-01\n"
            "R-1,Second copy,trigger,true,status=open,all,"
            "add tag: b,2026-12-01,5,2026-01-01,2026-11-01\n")
        rules, parse_findings = parse(content)
        findings = parse_findings + audit_rules(rules)
        summary = ztd.summarize(rules, findings, AS_OF)
        by_name = {entry["name"]: entry
                   for entry in summary["per_rule"]}
        self.assertEqual(by_name["First"]["score"], 0)
        self.assertEqual(by_name["Second copy"]["score"], 10)

    def test_empty_summary(self):
        summary = ztd.summarize([], [], AS_OF)
        self.assertEqual(summary["rules"], 0)
        self.assertEqual(summary["total_fires"], 0)
        self.assertEqual(summary["average_fires"], 0.0)
        self.assertIsNone(summary["most_fired"])


class TestOutput(unittest.TestCase):
    def test_text_clean(self):
        rules = [make_rule()]
        summary = ztd.summarize(rules, [], AS_OF)
        text = ztd.render_text(rules, [], summary)
        self.assertIn("All rules clean.", text)
        self.assertIn("Per-rule risk table:", text)
        self.assertIn("Fire-count summary:", text)

    def test_json_round_trip(self):
        rule = make_rule(actions=[])
        findings = audit_rules([rule])
        summary = ztd.summarize([rule], findings, AS_OF)
        data = json.loads(ztd.render_json([rule], findings, summary))
        self.assertEqual(data["rules"], 1)
        self.assertEqual(data["errors"], 1)
        self.assertEqual(data["findings"][0]["check"], "no-actions")
        self.assertEqual(len(data["per_rule"]), 1)

    def test_finding_str(self):
        finding = ztd.Finding("R-1", "no-actions", "error",
                              "rule has no actions")
        self.assertEqual(str(finding),
                         "ERROR [no-actions] R-1: rule has no actions")


class TestCli(unittest.TestCase):
    def test_sample_counts(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        deleted = os.path.join(EXAMPLES, "deleted.txt")
        code, out, _err = run_cli(
            [path, "--deleted-file", deleted, "--as-of",
             "2026-12-03"])
        self.assertEqual(code, 0)
        self.assertIn("Rules: 28, active: 27, inactive: 1, "
                      "triggers: 22, automations: 5, findings: 28, "
                      "errors: 21, warnings: 7", out)
        self.assertIn("Total fires: 4074, rules fired: 26, "
                      "never fired: 1", out)
        self.assertIn("Most fired: R-109 (Hourly nudge forever) "
                      "with 900 fires", out)

    def test_sample_check_exit_1(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        deleted = os.path.join(EXAMPLES, "deleted.txt")
        code, _out, _err = run_cli(
            [path, "--deleted-file", deleted, "--as-of",
             "2026-12-03", "--check"])
        self.assertEqual(code, 1)

    def test_sample_without_deleted_file(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        code, out, _err = run_cli([path, "--as-of", "2026-12-03"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 26, errors: 19, warnings: 7", out)

    def test_sample_idle_days_200(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        deleted = os.path.join(EXAMPLES, "deleted.txt")
        code, out, _err = run_cli(
            [path, "--deleted-file", deleted, "--as-of",
             "2026-12-03", "--idle-days", "200"])
        self.assertIn("findings: 27, errors: 20, warnings: 7", out)
        self.assertNotIn("idle-rule", out)

    def test_sample_min_fires_10(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        deleted = os.path.join(EXAMPLES, "deleted.txt")
        code, out, _err = run_cli(
            [path, "--deleted-file", deleted, "--as-of",
             "2026-12-03", "--min-fires", "10"])
        self.assertIn("findings: 31, errors: 21, warnings: 10", out)
        self.assertIn("low-fires", out)

    def test_sample_max_actions_6(self):
        path = os.path.join(EXAMPLES, "sample.csv")
        deleted = os.path.join(EXAMPLES, "deleted.txt")
        code, out, _err = run_cli(
            [path, "--deleted-file", deleted, "--as-of",
             "2026-12-03", "--max-actions", "6"])
        self.assertIn("findings: 26, errors: 21, warnings: 5", out)
        self.assertNotIn("too-many-actions", out)

    def test_clean_passes(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, out, _err = run_cli([path, "--as-of", "2026-12-03",
                                   "--check"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 0, errors: 0, warnings: 0", out)
        self.assertIn("All rules clean.", out)

    def test_warnings_only_check_and_strict(self):
        path = os.path.join(EXAMPLES, "warnings-only.csv")
        code, out, _err = run_cli([path, "--as-of", "2026-12-03",
                                   "--check"])
        self.assertEqual(code, 0)
        self.assertIn("findings: 3, errors: 0, warnings: 3", out)
        code, _out, _err = run_cli([path, "--as-of", "2026-12-03",
                                    "--check", "--strict"])
        self.assertEqual(code, 1)

    def test_json_flag(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, out, _err = run_cli([path, "--as-of", "2026-12-03",
                                   "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["rules"], 4)
        self.assertEqual(data["findings"], [])

    def test_out_flag(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        out_path = write_file("", suffix=".txt")
        try:
            code, out, _err = run_cli(
                [path, "--as-of", "2026-12-03", "--out", out_path])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            self.assertIn("All rules clean.",
                          open(out_path, encoding="utf-8").read())
        finally:
            os.unlink(out_path)

    def test_missing_file_exit_2(self):
        code, _out, err = run_cli(["/tmp/no-such-ztd.csv"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_bad_as_of_exit_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _out, err = run_cli([path, "--as-of", "banana"])
        self.assertEqual(code, 2)
        self.assertIn("not a readable date", err)

    def test_negative_flag_exit_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        for flag in ("--idle-days", "--min-fires", "--max-actions"):
            code, _out, err = run_cli([path, flag, "-1"])
            self.assertEqual(code, 2)
            self.assertIn("must be at least 0", err)

    def test_missing_deleted_file_exit_2(self):
        path = os.path.join(EXAMPLES, "clean.csv")
        code, _out, err = run_cli(
            [path, "--deleted-file", "/tmp/no-such-ztd.txt"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)


if __name__ == "__main__":
    unittest.main()
