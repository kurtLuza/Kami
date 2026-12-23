from django.test import SimpleTestCase

from attendance.rules import Rules, calculate


def t(value):
    if value is None:
        return None
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def calc(clock_in, clock_out, **rules):
    return calculate(t(clock_in), t(clock_out), Rules(**rules))


class CalculateTests(SimpleTestCase):
    def payable(self, r):
        return r.regular + r.ot

    def test_brief_cases(self):
        maria = calc("9:07", "18:45")
        self.assertEqual((maria.late, maria.ot, self.payable(maria), maria.flags), (0, 0, 480, ()))
        john = calc("9:14", "19:12")
        self.assertEqual((john.late, john.ot, self.payable(john)), (14, 30, 496))
        self.assertEqual([f.type for f in john.flags], ["LATE"])
        anna = calc("8:55", None)
        self.assertFalse(anna.computable)
        self.assertEqual([f.type for f in anna.flags], ["MISSING_OUT"])

    def test_grace_boundary(self):
        self.assertEqual(calc("9:10", "18:00").late, 0)
        self.assertEqual(calc("9:11", "18:00").late, 11)

    def test_early_departure(self):
        r = calc("9:08", "17:50")
        self.assertEqual((r.late, r.early, r.regular), (0, 10, 470))
        self.assertEqual([f.type for f in r.flags], ["EARLY"])

    def test_lunch_not_deducted_twice(self):
        r = calc("13:30", "18:00")
        self.assertEqual((r.late, r.regular), (210, 270))

    def test_rounding_modes(self):
        outs = ["18:44", "18:45", "19:14", "19:15"]
        self.assertEqual([calc("9:00", o).ot for o in outs], [0, 0, 30, 30])
        self.assertEqual([calc("9:00", o, ot_round_up_from=15).ot for o in outs], [0, 30, 30, 60])

    def test_unusual_ot(self):
        r = calc("9:00", "20:30")
        self.assertEqual([(f.type, f.minutes) for f in r.flags], [("UNUSUAL_OT", 120)])

    def test_missing_and_invalid(self):
        self.assertEqual([f.type for f in calc(None, "18:00").flags], ["MISSING_IN"])
        self.assertEqual([f.type for f in calc(None, None).flags], ["ABSENT"])
        for out in ["9:00", "8:00"]:
            r = calc("9:00", out)
            self.assertEqual(([f.type for f in r.flags], r.computable), (["INVALID"], False))

    def test_outside_shift_never_negative(self):
        self.assertEqual(calc("7:00", "8:00").regular, 0)
        r = calc("19:00", "21:00")
        self.assertEqual((r.regular, r.late), (0, 480))
