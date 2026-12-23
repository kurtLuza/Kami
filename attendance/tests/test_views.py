from django.test import TestCase

from attendance import services
from attendance.models import Decision, Employee
from attendance.seed import seed
from attendance.timeutil import parse_time


class ViewTests(TestCase):
    def setUp(self):
        seed()

    def pk(self, name):
        return services.records().get(employee__name=name).pk

    def row(self, pk, shown_in, shown_out, typed_in, typed_out):
        return {f"shown-in-{pk}": shown_in, f"shown-out-{pk}": shown_out, f"in-{pk}": typed_in, f"out-{pk}": typed_out}

    def test_edit_replaces_originals_and_clears_decisions(self):
        record = services.records().get(pk=self.pk("John"))
        services.decide(record, "LATE", "approve")
        self.client.post("/punches/", self.row(record.pk, "9:14", "19:12", "9:30", "19:12"))
        record.refresh_from_db()
        self.assertEqual((record.clock_in, record.decisions.count()), (parse_time("9:30"), 0))

    def test_stale_page_cannot_undo_a_correction(self):
        record = services.records().get(pk=self.pk("John"))
        services.adjust(record, parse_time("9:05"), parse_time("19:12"), "badge reader")
        for typed in ["9:14", "9:30"]:  # untouched, then edited
            self.client.post("/punches/", self.row(record.pk, "9:14", "19:12", typed, "19:12"))
            record.refresh_from_db()
            self.assertEqual((record.adjust_reason, record.clock_in), ("badge reader", parse_time("9:14")))

    def test_old_button_cannot_approve_new_minutes(self):
        pk = self.pk("John")
        services.set_punches(services.records().get(pk=pk), parse_time("11:00"), parse_time("19:12"))
        data = {"flag": "LATE", "action": "approve", "minutes": "14"}
        self.assertContains(self.client.post(f"/records/{pk}/decide/", data, follow=True), "minutes changed")
        self.assertEqual(Decision.objects.count(), 0)

    def test_buttons_post_the_minutes_they_show(self):
        data = {"flag": "LATE", "action": "approve", "minutes": "14"}
        self.assertContains(self.client.get("/exceptions/"), 'name="minutes" value="14"')
        self.client.post(f"/records/{self.pk('John')}/decide/", data)
        self.assertEqual(Decision.objects.count(), 1)

    def test_page_from_before_reset_gets_a_message(self):
        pk = self.pk("John")
        self.client.post("/reset/")
        for url, data in [("/punches/", self.row(pk, "9:14", "19:12", "9:00", "19:12")), (f"/records/{pk}/decide/", {})]:
            self.assertContains(self.client.post(url, data, follow=True), "changed or was reset")

    def test_pay_details_explain_the_figure(self):
        response = self.client.get("/exceptions/")
        for text in ["View pay details", "<dd>8 hrs</dd>", "−14 min", "+30 min", "Payable if approved as shown", "8.27 hrs"]:
            self.assertContains(response, text)
        services.decide(services.records().get(pk=self.pk("John")), "LATE", "reject", "traffic advisory")
        response = self.client.get("/payroll/")
        for text in ["Late waived by manager", "traffic advisory", "8.5 hrs"]:
            self.assertContains(response, text)

    def test_payroll_shows_everyone_with_the_verdict(self):
        response = self.client.get("/payroll/")
        for text in ["John", "Late: waiting for review", "not sent yet", "No issue"]:
            self.assertContains(response, text)
        data = {"flag": "LATE", "action": "approve", "minutes": "14"}
        response = self.client.post(f"/records/{self.pk('John')}/decide/", data, follow=True)
        self.assertContains(response, "See the result on the Payroll page")
        self.assertContains(self.client.get("/payroll/"), "14 min deducted")

    def test_each_employee_has_their_own_save(self):
        response = self.client.get("/")
        pk = self.pk("John")
        self.assertContains(response, f'<form id="row-{pk}"')
        self.assertContains(response, f'form="row-{pk}" name="in-{pk}"')
        self.assertContains(response, f'form="row-{pk}" name="shown-out-{pk}"')
        self.assertContains(response, f'id="pay-{pk}"')
        self.assertNotContains(response, "Save times")
        data = self.row(pk, "9:14", "19:12", "9:14", "19:12")
        self.assertContains(self.client.post("/punches/", data, follow=True), "Nothing changed")

    def test_message_appears_under_its_row(self):
        pk = self.pk("John")
        data = self.row(pk, "9:14", "19:12", "2312", "19:12")
        response = self.client.post("/punches/", {**data, "next": "/"})
        self.assertEqual(response.headers["Location"], f"/#record-{pk}")
        page = self.client.get("/").content.decode()
        row, error = page.index(f'id="record-{pk}"'), page.index("is not a time")
        self.assertTrue(row < error < page.index(f'id="record-{self.pk("Anna")}"'))

    def test_saving_one_row_leaves_the_others_alone(self):
        john, maria = self.pk("John"), self.pk("Maria")
        self.client.post("/punches/", self.row(john, "9:14", "19:12", "9:30", "19:12"))
        self.assertEqual(services.records().get(pk=maria).clock_out, parse_time("18:45"))
        self.assertEqual(services.records().get(pk=maria).logs.count(), 0)

    def test_clock_out_before_clock_in_is_not_saved(self):
        pk = self.pk("John")
        response = self.client.post("/punches/", self.row(pk, "9:14", "19:12", "9:14", "2:12"), follow=True)
        self.assertContains(response, "Overtime into the next day is not allowed")
        self.assertContains(response, "for the afternoon, type 14:12")
        self.client.post(f"/records/{pk}/adjust/", {"in": "9:14", "out": "9:14", "reason": "x"})
        record = services.records().get(pk=pk)
        self.assertEqual((record.effective_out, record.logs.count()), (parse_time("19:12"), 0))

    def test_pages_render(self):
        for url in ["/", "/?page=2", "/?page=abc&site=x", "/?site=99999999999999999999", "/exceptions/", "/payroll/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get("/"), "8.27 hrs")

    def test_pending_is_not_in_csv(self):
        body = self.client.get("/payroll.csv").content.decode()
        self.assertIn("Maria", body)
        self.assertNotIn("John", body)

    def test_csv_formula_neutralised(self):
        Employee.objects.filter(name="Maria").update(name="=HYPERLINK(1)")
        self.assertIn("'=HYPERLINK(1)", self.client.get("/payroll.csv").content.decode())

    def test_state_changes_need_post(self):
        for url in ["/punches/", "/reset/", f"/records/{self.pk('John')}/decide/"]:
            self.assertEqual(self.client.get(url).status_code, 405, url)

    def test_bad_input_saves_nothing(self):
        pk = self.pk("John")
        response = self.client.post("/punches/", self.row(pk, "9:14", "19:12", "25:99", "19:12"), follow=True)
        self.assertContains(response, "is not a time")
        response = self.client.post(f"/records/{pk}/decide/", {"flag": "UNUSUAL_OT", "action": "approve"}, follow=True)
        self.assertContains(response, "no longer available")
        self.client.post(f"/records/{pk}/adjust/", {"in": "nine", "out": "", "reason": "x"})
        self.assertEqual(services.records().get(pk=pk).effective_in, parse_time("9:14"))
        self.assertEqual(Decision.objects.count(), 0)

    def test_saving_unchanged_rows_keeps_adjustment(self):
        record = services.records().get(pk=self.pk("John"))
        services.adjust(record, parse_time("9:05"), parse_time("19:12"), "badge reader")
        self.client.post("/punches/", self.row(record.pk, "9:05", "19:12", "9:05", "19:12"))
        record.refresh_from_db()
        self.assertEqual((record.clock_in, record.adjust_reason), (parse_time("9:14"), "badge reader"))

    def test_external_next_is_ignored(self):
        response = self.client.post(f"/records/{self.pk('John')}/reopen/", {"next": "https://evil.example/"})
        self.assertEqual(response.headers["Location"], f"/#record-{self.pk('John')}")
