import datetime
import os

from django.contrib.auth.models import Permission, User
from django.db import transaction

from .models import AttendanceRecord, Employee, RuleSettings, Site
from .timeutil import parse_time

WORK_DATE = datetime.date(2026, 12, 23)
DEMO_USER = "demo"
DEMO_PERMISSIONS = [
    "view_rulesettings", "change_rulesettings", "view_attendancerecord", "change_attendancerecord",
    "view_site", "view_employee", "view_auditlog", "view_decision",
]
SAMPLE = [
    ("Maria", "North", "9:07", "18:45"), ("John", "North", "9:14", "19:12"), ("Anna", "South", "8:55", ""),
    ("Ben", "South", "9:08", "17:50"), ("Carla", "East", "9:00", "20:35"), ("Dino", "East", "9:10", "18:00"),
    ("Ella", "North", "9:11", "18:00"), ("Paolo", "South", "", "18:05"), ("Grace", "East", "8:45", "19:00"),
    ("Hans", "North", "18:00", "9:00"), ("Ivy", "South", "13:30", "18:00"), ("Jose", "East", "", ""),
    ("Kim", "North", "9:05", "18:10"), ("Leo", "South", "8:58", "19:35"), ("Mona", "East", "9:20", "20:45"),
]


def _ensure_users():
    demo, created = User.objects.get_or_create(username=DEMO_USER)
    demo.is_staff, demo.is_superuser, demo.is_active = True, False, True
    # The password never lives in the code. Without the env var, an existing one is left as it is.
    if password := os.environ.get("DEMO_PASSWORD"):
        demo.set_password(password)
    elif created:
        demo.set_unusable_password()
    demo.save()
    demo.groups.clear()
    demo.user_permissions.set(
        Permission.objects.filter(content_type__app_label="attendance", codename__in=DEMO_PERMISSIONS)
    )
    name, password = os.environ.get("DJANGO_SUPERUSER_USERNAME"), os.environ.get("DJANGO_SUPERUSER_PASSWORD")
    if name and password and name != DEMO_USER and not User.objects.filter(username=name).exists():
        User.objects.create_superuser(name, "", password)


@transaction.atomic
def seed(reset=False):
    if reset:
        Site.objects.all().delete()  # cascades to employees, records, decisions and logs
        RuleSettings.objects.all().delete()
    if reset or not Employee.objects.exists():
        for number, (name, site_name, clock_in, clock_out) in enumerate(SAMPLE, 1):
            site, _ = Site.objects.get_or_create(name=site_name)
            employee = Employee.objects.create(code=f"EMP{number:03d}", name=name, site=site)
            AttendanceRecord.objects.create(
                employee=employee, date=WORK_DATE, clock_in=parse_time(clock_in), clock_out=parse_time(clock_out)
            )
    RuleSettings.load()
    _ensure_users()
