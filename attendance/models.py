import datetime

from django.core.exceptions import ValidationError
from django.db import models

from .rules import Rules
from .timeutil import to_minutes


class Site(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Employee(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=80)
    site = models.ForeignKey(Site, on_delete=models.CASCADE)

    def __str__(self):
        return self.name


class AttendanceRecord(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    date = models.DateField()
    clock_in = models.TimeField(null=True, blank=True)
    clock_out = models.TimeField(null=True, blank=True)
    adjusted_in = models.TimeField(null=True, blank=True)
    adjusted_out = models.TimeField(null=True, blank=True)
    # A non-empty reason marks the record as adjusted; adjusted times may then be blank.
    adjust_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="one_record_per_day")]

    def __str__(self):
        return f"{self.employee} {self.date}"

    @property
    def is_adjusted(self):
        return bool(self.adjust_reason)

    @property
    def effective_in(self):
        return self.adjusted_in if self.is_adjusted else self.clock_in

    @property
    def effective_out(self):
        return self.adjusted_out if self.is_adjusted else self.clock_out


class Decision(models.Model):
    record = models.ForeignKey(AttendanceRecord, on_delete=models.CASCADE, related_name="decisions")
    flag_type = models.CharField(max_length=20)
    action = models.CharField(max_length=10, choices=[("approve", "Approve"), ("reject", "Reject")])
    minutes = models.PositiveIntegerField()
    reason = models.CharField(max_length=200, blank=True)
    decided_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["record", "flag_type"], name="one_decision_per_flag")]


class RuleSettings(models.Model):
    shift_start = models.TimeField(default=datetime.time(9, 0))
    shift_end = models.TimeField(default=datetime.time(18, 0))
    lunch_start = models.TimeField(default=datetime.time(12, 0))
    lunch_end = models.TimeField(default=datetime.time(13, 0))
    grace_minutes = models.PositiveIntegerField(default=10)
    ot_start = models.TimeField("overtime starts", default=datetime.time(18, 30))
    ot_block_minutes = models.PositiveIntegerField("overtime block (minutes)", default=30)
    ot_round_up_from = models.PositiveIntegerField(
        "round overtime up from (minutes)",
        null=True,
        blank=True,
        help_text="Blank: always round down. 15: a leftover of 15 minutes or more counts as a full block.",
    )
    unusual_ot_minutes = models.PositiveIntegerField("overtime that needs approval (minutes)", default=120)

    class Meta:
        verbose_name_plural = "rule settings"

    def __str__(self):
        return "Payroll rules"

    def clean(self):
        errors = {}
        if self.ot_block_minutes is not None and self.ot_block_minutes < 1:
            errors["ot_block_minutes"] = "Must be at least 1."
        elif self.ot_round_up_from is not None and not 1 <= self.ot_round_up_from <= (self.ot_block_minutes or 0):
            errors["ot_round_up_from"] = "Leave blank, or use 1 up to the block size."
        for start, end in (("shift_start", "shift_end"), ("lunch_start", "lunch_end")):
            a, b = getattr(self, start), getattr(self, end)
            if a and b and a >= b:
                errors[end] = "Must be after the start time."
        if self.ot_start and self.shift_end and self.ot_start < self.shift_end:
            errors["ot_start"] = "Cannot be before the shift ends, or that time would be paid twice."
        if errors:
            raise ValidationError(errors)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def to_rules(self):
        times = ("shift_start", "shift_end", "lunch_start", "lunch_end", "ot_start")
        numbers = ("grace_minutes", "ot_block_minutes", "ot_round_up_from", "unusual_ot_minutes")
        return Rules(
            **{name: to_minutes(getattr(self, name)) for name in times},
            **{name: getattr(self, name) for name in numbers},
        )


class AuditLog(models.Model):
    record = models.ForeignKey(AttendanceRecord, on_delete=models.CASCADE, related_name="logs")
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return self.message
