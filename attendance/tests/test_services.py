import os
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase

from attendance import services
from attendance.models import AttendanceRecord, Employee, RuleSettings
from attendance.seed import DEMO_USER, seed
from attendance.timeutil import duration, hours, parse_time


class ServiceTests(TestCase):
    def setUp(self):
        seed()

    def record(self, name):
        return services.records().get(employee__name=name)

    def ev(self, name):
        return services.evaluate(self.record(name))

    def test_durations_read_in_hours(self):
        self.assertEqual(
            [duration(m) for m in (0, 14, 60, 90, 150, 480)],
            ["0 min", "14 min", "1 hr", "1 hr 30 min", "2 hrs 30 min", "8 hrs"],
        )

    def test_brief_rows(self):
        self.assertEqual((self.ev("Maria").status, hours(self.ev("Maria").payable)), ("ready", "8.0"))
        self.assertEqual((self.ev("John").status, self.ev("John").payable), ("pending", None))
        services.decide(self.record("John"), "LATE", "approve")
        self.assertEqual((self.ev("John").payable, hours(self.ev("John").payable)), (496, "8.27"))
        self.assertEqual(self.ev("Anna").status, "pending")

    def test_reject_late_needs_reason_and_pays_it_back(self):
        with self.assertRaises(services.DecisionError):
            services.decide(self.record("John"), "LATE", "reject")
        services.decide(self.record("John"), "LATE", "reject", "traffic advisory")
        self.assertEqual(self.ev("John").regular, 480)

    def test_unusual_ot_and_rejected_day(self):
        services.decide(self.record("Carla"), "UNUSUAL_OT", "reject", "not authorised")
        self.assertEqual((self.ev("Carla").ot, self.ev("Carla").payable), (0, 480))
        services.decide(self.record("Anna"), "MISSING_OUT", "reject", "no proof")
        self.assertEqual(self.ev("Anna").payable, 0)

    def test_two_flags_need_two_decisions(self):
        services.decide(self.record("Mona"), "LATE", "approve")
        self.assertEqual(self.ev("Mona").status, "pending")
        services.decide(self.record("Mona"), "UNUSUAL_OT", "approve")
        self.assertEqual((self.ev("Mona").status, self.ev("Mona").payable), ("approved", 580))

    def test_other_decisions_adjust_reason_and_reopen(self):
        services.decide(self.record("Ben"), "EARLY", "reject", "sent home")
        self.assertEqual(self.ev("Ben").payable, 480)
        services.reopen(self.record("Ben"))
        self.assertEqual(self.ev("Ben").status, "pending")
        for name, flag, action in [("Jose", "ABSENT", "approve"), ("Hans", "INVALID", "reject")]:
            services.decide(self.record(name), flag, action, "checked")
            self.assertEqual(self.ev(name).payable, 0)
        with self.assertRaises(services.DecisionError):
            services.adjust(self.record("Ben"), parse_time("9:00"), parse_time("18:00"), " ")

    def test_overtime_cannot_start_inside_the_shift(self):
        rules = RuleSettings.load()
        rules.ot_start = parse_time("17:00")
        with self.assertRaises(ValidationError):
            rules.full_clean()

    def test_unoffered_choice_is_refused(self):
        for name, flag, action in [("Anna", "MISSING_OUT", "approve"), ("Maria", "LATE", "approve")]:
            with self.assertRaises(services.DecisionError):
                services.decide(self.record(name), flag, action)

    def test_adjust_across_grace_keeps_original(self):
        services.adjust(self.record("John"), parse_time("9:05"), parse_time("19:12"), "badge reader")
        ev = self.ev("John")
        self.assertEqual((ev.status, ev.payable), ("ready", 510))
        self.assertEqual(ev.record.clock_in, parse_time("9:14"))

    def test_rule_change_reopens_approval(self):
        services.decide(self.record("John"), "LATE", "approve")
        rules = RuleSettings.load()
        rules.shift_start = parse_time("9:01")
        rules.save()
        self.assertEqual(self.ev("John").status, "pending")

    @mock.patch.dict(os.environ, {"DEMO_PASSWORD": ""})
    def test_demo_password_survives_reset_without_the_env_var(self):
        user = User.objects.get(username=DEMO_USER)
        user.set_password("set-by-hand")
        user.save()
        seed(reset=True)
        self.assertTrue(User.objects.get(username=DEMO_USER).check_password("set-by-hand"))

    @mock.patch.dict(os.environ, {"DEMO_PASSWORD": "test-only-password"})
    def test_seed_twice_then_reset(self):
        seed()
        seed()
        self.assertEqual(Employee.objects.count(), 15)
        rules = RuleSettings.load()
        rules.grace_minutes = 99
        rules.save()
        user = User.objects.get(username=DEMO_USER)
        user.set_password("changed")
        user.save()
        seed(reset=True)
        self.assertEqual((AttendanceRecord.objects.count(), RuleSettings.load().grace_minutes), (15, 10))
        user = User.objects.get(username=DEMO_USER)
        self.assertTrue(user.check_password("test-only-password"))
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.has_perm("auth.change_user"))
